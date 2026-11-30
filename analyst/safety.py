"""Safety checks for generated SQL.

Only read only queries are allowed. This module is the gate between
the LLM output and the database. Nothing reaches SQLite unless it
passes here first.
"""

import re

FORBIDDEN = (
    "insert",
    "update",
    "delete",
    "drop",
    "alter",
    "create",
    "truncate",
    "replace",
    "grant",
    "revoke",
    "attach",
    "detach",
    "pragma",
    "vacuum",
    "reindex",
    "into",
)


def validate_sql(sql):
    """Check one SQL string. Return (True, None) or (False, reason)."""
    if sql is None:
        return False, "No SQL was generated."
    text = sql.strip()
    if not text:
        return False, "SQL is empty."
    if text.endswith(";"):
        text = text[:-1].strip()
    if ";" in text:
        return False, "Only one statement is allowed."
    if "--" in text or "/*" in text or "*/" in text:
        return False, "SQL comments are not allowed."
    first = text.split(None, 1)[0].lower() if text.split() else ""
    if first not in ("select", "with"):
        return False, "Only SELECT or WITH queries are allowed."
    lowered = text.lower()
    for word in FORBIDDEN:
        if re.search(r"\b" + re.escape(word) + r"\b", lowered):
            return False, "Forbidden keyword found: " + word
    return True, None
