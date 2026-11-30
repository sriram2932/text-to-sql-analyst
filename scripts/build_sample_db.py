"""Build the sample SQLite database from the CSVs in data/.

Usage:
    python scripts/build_sample_db.py
    python scripts/build_sample_db.py --db data/sample.db

The data is sample data I made up to follow realistic Singapore
construction patterns. It is not from a real project or a real client.
"""

import argparse
import csv
import os
import sqlite3
import sys

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def load_csv(path):
    with open(path, newline="", encoding="utf-8") as handle:
        return list(csv.DictReader(handle))


def build(db_path, data_dir):
    if os.path.exists(db_path):
        os.remove(db_path)
    conn = sqlite3.connect(db_path)
    try:
        conn.execute(
            "CREATE TABLE projects ("
            "project_code TEXT PRIMARY KEY, name TEXT, type TEXT, "
            "start_date TEXT, status TEXT)"
        )
        conn.execute(
            "CREATE TABLE boq_items ("
            "id INTEGER PRIMARY KEY, project_code TEXT, trade TEXT, "
            "description TEXT, unit TEXT, quantity REAL, rate REAL)"
        )
        conn.execute(
            "CREATE TABLE variations ("
            "id INTEGER PRIMARY KEY, project_code TEXT, description TEXT, "
            "amount REAL, status TEXT)"
        )
        projects = load_csv(os.path.join(data_dir, "projects.csv"))
        for row in projects:
            conn.execute(
                "INSERT INTO projects VALUES (?, ?, ?, ?, ?)",
                (row["project_code"], row["name"], row["type"], row["start_date"], row["status"]),
            )
        items = load_csv(os.path.join(data_dir, "boq_items.csv"))
        for row in items:
            conn.execute(
                "INSERT INTO boq_items (project_code, trade, description, unit, quantity, rate) "
                "VALUES (?, ?, ?, ?, ?, ?)",
                (row["project_code"], row["trade"], row["description"], row["unit"], float(row["quantity"]), float(row["rate"])),
            )
        variations = load_csv(os.path.join(data_dir, "variations.csv"))
        for row in variations:
            conn.execute(
                "INSERT INTO variations (project_code, description, amount, status) "
                "VALUES (?, ?, ?, ?)",
                (row["project_code"], row["description"], float(row["amount"]), row["status"]),
            )
        conn.commit()
    finally:
        conn.close()
    print("Built " + db_path)
    print("Projects: " + str(len(projects)))
    print("BOQ items: " + str(len(items)))
    print("Variations: " + str(len(variations)))
    return len(projects), len(items), len(variations)


def main(argv=None):
    parser = argparse.ArgumentParser()
    parser.add_argument("--db", default=os.path.join(REPO_ROOT, "data", "sample.db"))
    parser.add_argument("--data-dir", default=os.path.join(REPO_ROOT, "data"))
    args = parser.parse_args(argv)
    build(args.db, args.data_dir)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
