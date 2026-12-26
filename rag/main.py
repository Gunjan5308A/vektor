"""Command-line program for the simple local RAG application."""

import argparse
import json

from .loader import load_documents
from .rag import RAG


def main():
    parser = argparse.ArgumentParser(description="Simple local RAG with Ollama")
    commands = parser.add_subparsers(dest="command", required=True)

    index = commands.add_parser("index", help="add files to ChromaDB")
    index.add_argument("folder")
    index.add_argument("--db", default=".chroma")

    ask = commands.add_parser("ask", help="ask a question")
    ask.add_argument("question")
    ask.add_argument("--db", default=".chroma")
    ask.add_argument("--model", default="gemma4:e2b")
    ask.add_argument("--count", type=int, default=4)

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
