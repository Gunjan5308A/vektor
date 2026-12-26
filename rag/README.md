# Simple local RAG with OpenAI-compatible Ollama

This is a simple RAG application using LangChain, ChromaDB, and local Ollama models
configured via OpenAI-compatible API endpoints.

## Install

Install Ollama, then download the models:

```bash
ollama pull nomic-embed-text
ollama pull gemma4:e2b
```

Install Python packages:

```bash
pip install -r rag/requirements.txt
```

## Use as a Python framework

```python
from rag import RAG

# Initialize RAG with Ollama OpenAI-compatible base URL
# default base_url is http://localhost:11434/v1
rag = RAG()

# Add documents (list of string contents)
rag.add(["Document 1 content about machine learning",
         "Document 2 content about neural networks"])

# Ask a question
result = rag.ask("What is machine learning?")
print(result["answer"])
print("Sources:", result["sources"])
```

## Command-line interface

Put files in `docs/`, then index them:

```bash
python -m rag.main index ./docs
```

Ask a question:

```bash
python -m rag.main ask "What is this project about?"
```

## Configuration

Customize the Ollama base URL and model:

```python
rag = RAG(base_url="http://localhost:11434/v1", model="gemma4:e2b")
```

ChromaDB is saved in `.chroma/`. To use a different model or base URL, adjust the `RAG` constructor parameters.

If you used an older version of this project, remove `.chroma/` once and index again because the new version uses OpenAI-compatible embeddings.
