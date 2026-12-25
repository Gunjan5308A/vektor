"""Load text files as LangChain documents."""

import json
from pathlib import Path

from langchain_core.documents import Document


FILE_TYPES = {".txt", ".md", ".json", ".py", ".js", ".ts", ".html", ".css"}


def load_documents(folder: str) -> list[Document]:
    """Read supported files from a folder."""
    documents = []

    for path in sorted(Path(folder).rglob("*")):
        if path.is_file() and path.suffix.lower() in FILE_TYPES:
            text = path.read_text(encoding="utf-8", errors="replace")

            if path.suffix.lower() == ".json":
                text = json.dumps(json.loads(text), indent=2, ensure_ascii=False)

            if text.strip():
                documents.append(Document(page_content=text, metadata={"source": str(path)}))

    return documents
