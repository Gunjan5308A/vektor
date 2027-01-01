"""Create and search the local Chroma vector database (separate for 2d and 3d engines)."""

from pathlib import Path

from langchain_chroma import Chroma
from langchain_core.documents import Document
from langchain_openai import OpenAIEmbeddings
from langchain_text_splitters import RecursiveCharacterTextSplitter

from config import (
    CHROMA_DIR,
    EMBEDDING_MODEL,
    OLLAMA_BASE_URL,
    OLLAMA_API_KEY,
    RAG_CHUNK_SIZE,
    RAG_CHUNK_OVERLAP,
)


class VectorStore:
    """Split documents, create embeddings, and search ChromaDB.

    Uses a separate Chroma collection per engine type (2d or 3d), stored
    under the same persist_directory with distinct collection names.
    """

    ENGINE_COLLECTIONS = {"2d": "rag_2d", "3d": "rag_3d"}

    def __init__(self, folder=CHROMA_DIR, engine="2d", collection=None):
        engine = engine.lower()
        if engine not in self.ENGINE_COLLECTIONS:
            raise ValueError(f"engine must be one of {list(self.ENGINE_COLLECTIONS.keys())}, got {engine}")
        self.engine = engine
        collection_name = collection or self.ENGINE_COLLECTIONS[engine]
        embeddings = OpenAIEmbeddings(model=EMBEDDING_MODEL, base_url=OLLAMA_BASE_URL, api_key=OLLAMA_API_KEY)
        self.splitter = RecursiveCharacterTextSplitter(chunk_size=RAG_CHUNK_SIZE, chunk_overlap=RAG_CHUNK_OVERLAP)
        self.database = Chroma(
            collection_name=collection_name,
            persist_directory=str(folder),
            embedding_function=embeddings,
        )

    def add(self, documents: list[Document]) -> int:
        chunks = self.splitter.split_documents(documents)
        if chunks:
            self.database.add_documents(chunks)
        return len(chunks)

    def search(self, question: str, count=4) -> list[Document]:
        retriever = self.database.as_retriever(search_kwargs={"k": count})
        return retriever.invoke(question)
