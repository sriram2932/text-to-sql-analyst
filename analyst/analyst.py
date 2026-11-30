"""Core ask loop: generate SQL, validate it, run it read only, retry on error.

Max 3 attempts. If it still fails, return a clear failure with the
last error and the last query tried, never a made up answer.
"""

import sqlite3

from .llm_client import SCHEMA_TEXT, StubLLMClient
from .safety import validate_sql

MAX_ATTEMPTS = 3


def get_schema(db_path):
    """Read the live schema from the database, for the LLM prompt."""
    conn = sqlite3.connect("file:" + str(db_path) + "?mode=ro", uri=True)
    try:
        rows = conn.execute(
            "SELECT name, sql FROM sqlite_master "
            "WHERE type = 'table' AND name NOT LIKE 'sqlite_%' ORDER BY name"
        ).fetchall()
    finally:
        conn.close()
    lines = ["Tables:"]
    for name, sql in rows:
        lines.append(sql)
    return "\n".join(lines) if len(lines) > 1 else SCHEMA_TEXT


def run_query(db_path, sql):
    """Validate SQL, then run it on a read only connection."""
    ok, reason = validate_sql(sql)
    if not ok:
        raise ValueError("SQL failed validation: " + str(reason))
    conn = sqlite3.connect("file:" + str(db_path) + "?mode=ro", uri=True)
    try:
        cursor = conn.execute(sql)
        columns = [d[0] for d in cursor.description] if cursor.description else []
        rows = cursor.fetchall()
    finally:
        conn.close()
    return columns, rows


def _money(value):
    try:
        return "SGD {:,.2f}".format(float(value))
    except (TypeError, ValueError):
        return str(value)


def _is_number(value):
    return isinstance(value, (int, float))


def format_answer(question, columns, rows):
    """Turn query rows into a plain English answer."""
    lowered = question.lower()
    if not rows:
        return "I found no matching rows."
    if len(rows) == 1 and len(columns) == 1 and _is_number(rows[0][0]):
        value = rows[0][0]
        col = columns[0].lower()
        if "average" in lowered or "avg" in col:
            return "The average rate is " + _money(value) + "."
        if "count" in lowered or "count" in col:
            return "The count is " + str(int(value)) + "."
        if "variation" in lowered:
            return "The total variations amount is " + _money(value) + "."
        return "The total cost is " + _money(value) + "."
    if len(rows) == 1 and ("most expensive" in lowered or "cheapest" in lowered):
        row = dict(zip(columns, rows[0]))
        desc = row.get("description", "")
        amount = row.get("amount")
        label = "most expensive" if "most expensive" in lowered else "cheapest"
        if amount is not None:
            return (
                "The " + label + " BOQ item is " + str(desc)
                + " at " + _money(amount) + "."
            )
        return "The " + label + " BOQ item is " + str(desc) + "."
    if len(rows) == 1 and len(columns) >= 2:
        parts = []
        for col, value in zip(columns, rows[0]):
            if _is_number(value) and col.lower() in ("total_cost", "total_amount", "amount"):
                parts.append(col + ": " + _money(value))
            else:
                parts.append(col + ": " + str(value))
        return "Result: " + ", ".join(parts) + "."
    lines = []
    for row in rows:
        row_dict = dict(zip(columns, row))
        if "project_name" in row_dict and "total_cost" in row_dict:
            lines.append(
                str(row_dict["project_name"]) + ": " + _money(row_dict["total_cost"])
            )
        elif "trade" in row_dict and "item_count" in row_dict:
            lines.append(
                str(row_dict["trade"]) + ": " + str(row_dict["item_count"]) + " items"
            )
        elif "status" in row_dict and "total_amount" in row_dict:
            count = row_dict.get("variation_count")
            text = str(row_dict["status"]) + ": " + _money(row_dict["total_amount"])
            if count is not None:
                text += " (" + str(count) + " variations)"
            lines.append(text)
        elif "description" in row_dict and "amount" in row_dict:
            lines.append(
                str(row_dict["description"]) + ": " + _money(row_dict["amount"])
            )
        else:
            lines.append(
                ", ".join(str(v) for v in row)
            )
    if len(rows) > 10:
        return "\n".join(lines[:10]) + "\nAnd " + str(len(rows) - 10) + " more rows."
    return "\n".join(lines)


def ask(db_path, question, client=None):
    """Ask one question. Return a dict with the answer, SQL, rows and attempts."""
    if client is None:
        client = StubLLMClient()
    schema = get_schema(db_path)
    last_sql = None
    last_error = None
    attempts = 0
    for attempt in range(1, MAX_ATTEMPTS + 1):
        attempts = attempt
        sql = client.generate(
            question, schema, error=last_error, previous_sql=last_sql
        )
        if sql is None:
            return {
                "success": False,
                "answer": None,
                "sql": None,
                "columns": [],
                "rows": [],
                "row_count": 0,
                "attempts": attempts,
                "error": (
                    "I do not know how to turn that question into SQL. "
                    "Try one of the example questions."
                ),
            }
        last_sql = sql
        ok, reason = validate_sql(sql)
        if not ok:
            last_error = "SQL failed validation: " + str(reason)
            continue
        try:
            columns, rows = run_query(db_path, sql)
        except Exception as exc:  # noqa: BLE001 - error text is fed back to the client
            last_error = str(exc)
            continue
        answer = format_answer(question, columns, rows)
        return {
            "success": True,
            "answer": answer,
            "sql": sql,
            "columns": columns,
            "rows": rows,
            "row_count": len(rows),
            "attempts": attempts,
            "error": None,
        }
    return {
        "success": False,
        "answer": None,
        "sql": last_sql,
        "columns": [],
        "rows": [],
        "row_count": 0,
        "attempts": attempts,
        "error": last_error or "The query failed after 3 attempts.",
    }
