"""The simple RAG question-answering application."""

from langchain_openai import ChatOpenAI

from .vector_store import VectorStore


class RAG:
    """Search local documents and ask Ollama for an answer via OpenAI-compatible API."""

    def __init__(self, folder=".chroma", collection="documents", model="llama3.2", base_url="http://localhost:11434/v1"):
        self.store = VectorStore(folder, collection)
        self.chat = ChatOpenAI(model=model, temperature=0, base_url=base_url, api_key="ollama")

    def add(self, documents) -> int:
        return self.store.add(documents)

    def ask(self, question: str, count=4) -> dict:
        documents = self.store.search(question, count)
        context = "\n\n".join(
            f"Source: {doc.metadata.get('source')}\n{doc.page_content}"
            for doc in documents
        )

        prompt = f"""Answer using only the context below.
If the answer is missing, say: I do not know.

Context:
{context}

Question: {question}"""

        answer = self.chat.invoke(prompt)
        return {
            "answer": answer.content,
            "sources": [doc.metadata.get("source") for doc in documents],
        }
