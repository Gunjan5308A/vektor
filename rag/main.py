"""Command-line program for the simple local RAG application."""

import argparse
import json

from pathlib import Path

from config import CHROMA_DIR, LLM_MODEL, RAG_DEFAULT_K
from .loader import load_documents
from .rag import RAG


def main():
    parser = argparse.ArgumentParser(description="Simple local RAG with Ollama")
    commands = parser.add_subparsers(dest="command", required=True)

    index = commands.add_parser("index", help="add files to ChromaDB")
    index.add_argument("folder")
    index.add_argument("--db", default=str(CHROMA_DIR))

    ask = commands.add_parser("ask", help="ask a question")
    ask.add_argument("question")
    ask.add_argument("--db", default=str(CHROMA_DIR))
    ask.add_argument("--model", default=LLM_MODEL)
    ask.add_argument("--count", type=int, default=RAG_DEFAULT_K)

    args = parser.parse_args()

    if args.command == "index":
        rag = RAG(folder=args.db)
        total = rag.add(load_documents(args.folder))
        print(f"Added {total} chunks to {args.db}")
    else:
        rag = RAG(folder=args.db, model=args.model)
        print(json.dumps(rag.ask(args.question, args.count), indent=2))


if __name__ == "__main__":
    main()
