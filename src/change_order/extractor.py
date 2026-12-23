from __future__ import annotations

import json
import os
import re
import sys
from datetime import datetime
from typing import Any

from change_order import FIELDS

SYSTEM_PROMPT = """You are a strict construction contract data extraction engine.
Extract ONLY facts explicitly stated in the document.
NEVER guess, infer, or fabricate missing fields. If a field is not explicitly present, return null.

Return a single JSON object with keys:
- project_name (string or null)
- contract_number (string or null)
- change_order_number (string or null)
- date (string in YYYY-MM-DD format, or null)
- requested_by (string or null)
- description (concise string summarizing scope change, or null)
- amount (number or null: POSITIVE for cost increases/additions, NEGATIVE for credits/deductions/decreases; e.g., ($4,500.00) or DEDUCT $4,500 -> -4500.0)
- schedule_impact_days (integer or null: positive for extensions/delays, negative for acceleration, 0 if explicitly "no impact"/"0 days", null if not stated)
- approval_status ("approved", "pending", "rejected", "draft", or null)
- evidence (object mapping each of the 9 field names to an exact short substring copied from the document supporting that value, or null)
"""

MONTH_FORMATS = [
    "%Y-%m-%d",
    "%m/%d/%Y",
    "%m-%d-%Y",
    "%m/%d/%y",
    "%B %d, %Y",
    "%b %d, %Y",
    "%d %B %Y",
    "%d %b %Y",
]


def normalize_date(raw: str | None) -> str | None:
    if not raw or not isinstance(raw, str):
        return None
    cleaned = re.sub(r"(\d+)(st|nd|rd|th)", r"\1", raw.strip(), flags=re.IGNORECASE)
    cleaned = re.sub(r"\s+", " ", cleaned)
    for fmt in MONTH_FORMATS:
        try:
            return datetime.strptime(cleaned, fmt).strftime("%Y-%m-%d")
        except ValueError:
            continue
    return None


def _parse_money_tokens(text: str) -> list[tuple[float, str]]:
    """Find monetary amounts with surrounding context for sign disambiguation."""
    results: list[tuple[float, str]] = []
    pattern = re.compile(
        r"(?P<neg_ctx>\b(?:deduct|deduction|credit|decrease|reduction|omit|omission)\b.{0,25})?"
        r"(?P<paren_open>\()?\s*(?P<sign>[-+])?\s*\$\s*(?P<num>\d{1,3}(?:,\d{3})*(?:\.\d{1,2})?|\d+(?:\.\d{1,2})?)\s*(?P<paren_close>\))?",
        flags=re.IGNORECASE | re.DOTALL,
    )
    for m in pattern.finditer(text):
        raw_num = m.group("num").replace(",", "")
        try:
            val = float(raw_num)
        except ValueError:
            continue

        start = max(0, m.start() - 40)
        end = min(len(text), m.end() + 40)
        ctx = text[start:end]
        is_paren_neg = bool(m.group("paren_open") and m.group("paren_close"))
        is_minus = m.group("sign") == "-"
        has_deduct_ctx = bool(
            re.search(
                r"\b(deduct|deduction|credit|decrease|reduction|less)\b",
                ctx,
                flags=re.IGNORECASE,
            )
        )
        if is_paren_neg or is_minus or (has_deduct_ctx and m.group("sign") != "+"):
            val = -abs(val)
        results.append((val, ctx.strip()))
    return results


def deterministic_extract(text: str) -> dict[str, Any]:
    """Regex and keyword-based extraction used for cross-checking and offline fallback."""
    out: dict[str, Any] = {f: None for f in FIELDS}

    # Project Name
    m = re.search(
        r"(?:Project(?:\s*Name)?|Job\s*Name)\s*[:#\-]\s*([^\n\r]{3,100})",
        text,
        re.IGNORECASE,
    )
    if m:
        out["project_name"] = m.group(1).strip(" .:-")

    # Contract Number
    m = re.search(
        r"(?:Contract\s*(?:No\.?|Number|#)|Prime\s*Contract)\s*[:#\-]?\s*([A-Z0-9][A-Z0-9\-/]{2,30})",
        text,
        re.IGNORECASE,
    )
    if m:
        out["contract_number"] = m.group(1).strip()

    # Change Order Number
    m = re.search(
        r"(?:Change\s*Order\s*(?:No\.?|Number|#)|PCO|CO\s*#)\s*[:#\-]?\s*([A-Z0-9][A-Z0-9\-/]{1,20})",
        text,
        re.IGNORECASE,
    )
    if m:
        out["change_order_number"] = m.group(1).strip()

    # Date
    m = re.search(
        r"(?:Date(?:\s*Issued)?|CO\s*Date)\s*[:\-]\s*([A-Za-z0-9,\-/ ]{6,25})",
        text,
        re.IGNORECASE,
    )
    if m:
        out["date"] = normalize_date(m.group(1).strip())
    if not out["date"]:
        m2 = re.search(r"\b(\d{4}-\d{2}-\d{2}|\d{1,2}/\d{1,2}/\d{2,4})\b", text)
        if m2:
            out["date"] = normalize_date(m2.group(1))

    # Requested By
    m = re.search(
        r"(?:Requested\s*By|Initiated\s*By|Submitted\s*By|Requestor)\s*[:\-]\s*([^\n\r]{2,80})",
        text,
        re.IGNORECASE,
    )
    if m:
        out["requested_by"] = m.group(1).strip(" .:-")

    # Description
    m = re.search(
        r"(?:Description(?:\s*of\s*Change)?|Scope(?:\s*of\s*Work)?)\s*[:\-]\s*([^\n\r]+(?:\n(?![A-Z][a-zA-Z\s]{2,25}:)[^\n\r]+)*)",
        text,
        re.IGNORECASE,
    )
    if m:
        desc = re.sub(r"\s+", " ", m.group(1)).strip()
        out["description"] = desc[:400]

    # Amount: prioritize lines mentioning change order amount / total / net change
    money_hits = _parse_money_tokens(text)
    if money_hits:
        prioritized = [
            (val, ctx)
            for val, ctx in money_hits
            if re.search(
                r"(change\s*order\s*amount|net\s*change|total\s*change|amount|cost\s*impact|credit|deduct)",
                ctx,
                re.IGNORECASE,
            )
        ]
        out["amount"] = prioritized[-1][0] if prioritized else money_hits[-1][0]

    # Schedule Impact Days
    if re.search(
        r"\b(no\s+(?:schedule|time)\s+impact|no\s+time\s+extension|0\s*(?:calendar|working)?\s*days)\b",
        text,
        re.IGNORECASE,
    ):
        out["schedule_impact_days"] = 0
    else:
        m = re.search(
            r"(?:Schedule\s*Impact|Time\s*Extension|Contract\s*Time\s*(?:Increased|Decreased)\s*By)\s*[:\-]?\s*([+-]?\d{1,4})\s*(?:calendar|working|business)?\s*days?",
            text,
            re.IGNORECASE,
        )
        if not m:
            m = re.search(
                r"\b(?:extend(?:ed)?|delay(?:ed)?|add(?:itional)?)\s+(?:by\s+)?(\d{1,4})\s*(?:calendar|working|business)?\s*days?\b",
                text,
                re.IGNORECASE,
            )
        if m:
            days = int(m.group(1))
            if re.search(r"\b(reduc|accelerat|deduct|sav)\w*\b", m.group(0), re.IGNORECASE):
                days = -abs(days)
            out["schedule_impact_days"] = days

    # Approval Status
    if re.search(r"\b(not\s+approved|rejected|declined|denied|void)\b", text, re.IGNORECASE):
        out["approval_status"] = "rejected"
    elif re.search(r"\b(pending\s+approval|awaiting\s+signature|submitted\s+for\s+review|unapproved)\b", text, re.IGNORECASE):
        out["approval_status"] = "pending"
    elif re.search(r"\bdraft\b", text, re.IGNORECASE):
        out["approval_status"] = "draft"
    elif re.search(r"\b(approved|executed|accepted\s+by\s+owner)\b", text, re.IGNORECASE):
        out["approval_status"] = "approved"
    else:
        m = re.search(r"Status\s*[:\-]\s*(approved|pending|rejected|draft)", text, re.IGNORECASE)
        if m:
            out["approval_status"] = m.group(1).lower()

    return out


def _extract_json_block(raw: str) -> dict[str, Any]:
    raw = re.sub(r"<think>.*?</think>", "", raw, flags=re.DOTALL).strip()
    try:
        return json.loads(raw)
    except json.JSONDecodeError:
        m = re.search(r"\{.*\}", raw, re.DOTALL)
        if not m:
            raise
        return json.loads(m.group(0))


def llm_extract(text: str) -> tuple[dict[str, Any], dict[str, str | None]] | None:
    """Call OpenAI-compatible API via LLM_API_KEY and LLM_BASE_URL if configured."""
    api_key = os.getenv("LLM_API_KEY")
    base_url = os.getenv("LLM_BASE_URL")
    model = os.getenv("LLM_MODEL", "gpt-4o-mini")

    if not api_key and not base_url:
        return None

    from openai import OpenAI

    client = OpenAI(
        api_key=api_key or "ollama",
        base_url=base_url or None,
    )

    kwargs: dict[str, Any] = {
        "model": model,
        "temperature": 0.0,
        "messages": [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": f"Document text:\n\n{text}"},
        ],
    }

    try:
        resp = client.chat.completions.create(
            **kwargs, response_format={"type": "json_object"}
        )
    except Exception:
        # Some OpenAI-compatible local servers don't support response_format
        resp = client.chat.completions.create(**kwargs)

    content = resp.choices[0].message.content or "{}"
    parsed = _extract_json_block(content)

    values: dict[str, Any] = {}
    for f in FIELDS:
        val = parsed.get(f)
        if f == "date" and isinstance(val, str):
            val = normalize_date(val) or val
        elif f == "amount" and val is not None:
            try:
                val = float(val)
            except (TypeError, ValueError):
                val = None
        elif f == "schedule_impact_days" and val is not None:
            try:
                val = int(round(float(val)))
            except (TypeError, ValueError):
                val = None
        elif f == "approval_status" and isinstance(val, str):
            v = val.strip().lower()
            val = v if v in {"approved", "pending", "rejected", "draft"} else None
        values[f] = val

    evidence = parsed.get("evidence") or {}
    if not isinstance(evidence, dict):
        evidence = {}

    return values, {f: evidence.get(f) for f in FIELDS}


def run_extraction(text: str) -> tuple[dict[str, Any], dict[str, Any], dict[str, str | None], str]:
    """Run hybrid extraction; returns (primary_values, rule_values, evidence, mode)."""
    rule_values = deterministic_extract(text)

    try:
        llm_res = llm_extract(text)
    except Exception as exc:
        print(f"[warning] LLM call failed ({exc}); falling back to deterministic extractor.", file=sys.stderr)
        llm_res = None

    if llm_res is None:
        return rule_values, rule_values, {f: None for f in FIELDS}, "deterministic"

    llm_values, evidence = llm_res
    return llm_values, rule_values, evidence, "hybrid"