"""Command line interface for the Text to SQL Analyst.

Usage:
    python -m analyst ask "What is the total cost per project?"
    python -m analyst ask "What is the most expensive BOQ item?" --db data/sample.db
    python -m analyst examples
The SQL used is always shown, along with the row count and attempt count.
"""

import argparse
import os
import sys

from .analyst import ask
from .llm_client import EXAMPLE_QUESTIONS, get_client


def default_db_path():
    repo_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    return os.path.join(repo_root, "data", "sample.db")


def main(argv=None):
    parser = argparse.ArgumentParser(prog="analyst")
    sub = parser.add_subparsers(dest="command", required=True)

    ask_parser = sub.add_parser("ask", help="Ask a plain English question.")
    ask_parser.add_argument("question")
    ask_parser.add_argument("--db", default=None, help="Path to the SQLite database.")
    ask_parser.add_argument("--show-sql", action="store_true", help="Show the SQL used (it is shown by default).")

    sub.add_parser("examples", help="List example questions.")

    args = parser.parse_args(argv)
    if args.command == "examples":
        print("Example questions:")
        for question in EXAMPLE_QUESTIONS:
            print("- " + question)
        return 0

    db_path = args.db or default_db_path()
    if not os.path.exists(db_path):
        print("Database not found: " + db_path, file=sys.stderr)
        print("Build it first: python scripts/build_sample_db.py", file=sys.stderr)
        return 2
    result = ask(db_path, args.question, client=get_client())
    if not result["success"]:
        print("I could not answer that question.")
        print("Error: " + str(result["error"]))
        if result["sql"]:
            print("Last SQL tried: " + result["sql"])
        print("Attempts: " + str(result["attempts"]))
        return 1
    print(result["answer"])
    print()
    print("SQL used: " + result["sql"])
    print("Rows: " + str(result["row_count"]))
    print("Attempts: " + str(result["attempts"]))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
