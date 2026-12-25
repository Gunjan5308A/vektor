"""Create and search the local Chroma vector database."""

from langchain_chroma import Chroma
from langchain_core.documents import Document
from langchain_openai import OpenAIEmbeddings
from langchain_text_splitters import RecursiveCharacterTextSplitter


class VectorStore:
    """Split documents, create embeddings, and search ChromaDB."""

    def __init__(self, folder=".chroma", collection="documents"):
        embeddings = OpenAIEmbeddings(model="nomic-embed-text", base_url="http://localhost:11434/v1", api_key="ollama")
        self.splitter = RecursiveCharacterTextSplitter(chunk_size=1000, chunk_overlap=150)
        self.database = Chroma(
            collection_name=collection,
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
