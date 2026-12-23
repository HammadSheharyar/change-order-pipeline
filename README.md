# Change-Order Extraction Pipeline

## Usage
```bash
make install
# Optional for scanned PDFs:
make install-ocr

# Deterministic / offline mode:
make extract FILE=samples/co_01_clean_addition.txt

# With OpenAI or OpenAI-compatible open-source LLM (e.g., Ollama / Groq / OpenAI):
export LLM_API_KEY="your-key"
export LLM_BASE_URL="https://api.openai.com/v1" # or http://localhost:11434/v1 for Ollama
export LLM_MODEL="gpt-4o-mini"                 # or qwen2.5:7b
make extract FILE=samples/co_01_clean_addition.txt

make test