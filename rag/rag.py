"""The simple RAG question-answering application."""

from langchain_openai import ChatOpenAI

from config import CHROMA_DIR, LLM_MODEL, OLLAMA_BASE_URL, OLLAMA_API_KEY
from .vector_store import VectorStore


class RAG:
    """Search local documents and ask Ollama for an answer via OpenAI-compatible API."""

    def __init__(self, folder=CHROMA_DIR, collection="documents", model=LLM_MODEL, base_url=OLLAMA_BASE_URL):
        self.store = VectorStore(folder, engine="2d", collection=collection)
        self.chat = ChatOpenAI(model=model, temperature=0, base_url=base_url, api_key=OLLAMA_API_KEY)

    SYSTEM_PROMPT = """You are a helpful assistant for answering questions about software documentation and code examples.
Use the provided context to answer the user's question accurately.
If the answer is not found in the context, say "I do not know" rather than making up information.
Keep answers concise and directly address the question.
Cite your sources by mentioning the document source when relevant."""

    def add(self, documents) -> int:
        return self.store.add(documents)

    def match(self, query: str, k: int = 4) -> list[dict]:
        """Return the top-k documents most similar to the query, with cosine similarity scores.

        Uses ChromaDB's similarity search with score returns. The score returned by
        Chroma is the cosine *distance* (range ~0 to 2 for normalized embeddings), so we
        convert it to cosine similarity as: 1 - distance (clamped to [0, 1]).

        Returns a list of dicts, each with:
            - "document": the Document object
            - "similarity": cosine similarity in [0, 1] (1 = most similar)
        """
        raw = self.store.database.similarity_search_with_score(query, k=k)
        results = []
        for doc, score in raw:
            # Chroma cosine distance: 0 = identical, 2 = opposite for normalized vectors.
            similarity = max(0.0, 1.0 - float(score))
            results.append({
                "document": doc,
                "similarity": round(similarity, 4),
            })
        return results

    def ask(self, question: str, count=4) -> dict:
        documents = self.store.search(question, count)
        context = "\n\n".join(
            f"Source: {doc.metadata.get('source')}\n{doc.page_content}"
            for doc in documents
        )

        prompt = f"""{self.SYSTEM_PROMPT}

Context:
{context}

Question: {question}"""

        answer = self.chat.invoke(prompt)
        return {
            "answer": answer.content,
            "sources": [doc.metadata.get("source") for doc in documents],
        }
