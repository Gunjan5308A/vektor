"""Create and search the local Chroma vector database (separate for 2d and 3d engines)."""

from langchain_chroma import Chroma
from langchain_core.documents import Document
from langchain_openai import OpenAIEmbeddings
from langchain_text_splitters import RecursiveCharacterTextSplitter


class VectorStore:
    """Split documents, create embeddings, and search ChromaDB.

    Uses a separate Chroma collection per engine type (2d or 3d), stored
    under the same persist_directory with distinct collection names.
    """

    ENGINE_COLLECTIONS = {"2d": "rag_2d", "3d": "rag_3d"}

    def __init__(self, folder=".chroma", engine="2d", collection=None):
        engine = engine.lower()
        if engine not in self.ENGINE_COLLECTIONS:
            raise ValueError(f"engine must be one of {list(self.ENGINE_COLLECTIONS.keys())}, got {engine}")
        self.engine = engine
        collection_name = collection or self.ENGINE_COLLECTIONS[engine]
        embeddings = OpenAIEmbeddings(model="nomic-embed-text", base_url="http://localhost:11434/v1", api_key="ollama")
        self.splitter = RecursiveCharacterTextSplitter(chunk_size=1000, chunk_overlap=150)
        self.database = Chroma(
            collection_name=collection_name,
            persist_directory=folder,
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
