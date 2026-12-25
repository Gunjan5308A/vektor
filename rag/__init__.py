"""A small local ChromaDB retrieval-augmented generation pipeline."""

from .loader import load_documents
from .rag import RAG

LocalRAG = RAG

__all__ = ["RAG", "LocalRAG", "load_documents"]
