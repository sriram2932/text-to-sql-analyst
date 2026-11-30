"""Tests for the Text to SQL Analyst.

Expected numbers below were checked against the sample database
built from data/*.csv: 54 BOQ items, 3 projects, 9 variations.
Totals: Tampines SGD 662,750, Jurong West SGD 538,554,
Woodlands SGD 419,760, grand total SGD 1,621,064.
"""

import os
import sqlite3
import subprocess
import sys

import pytest

from analyst.analyst import ask, run_query
from analyst.llm_client import SCHEMA_TEXT, StubLLMClient
from analyst.safety import validate_sql
from scripts.build_sample_db import build

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
STUB = StubLLMClient()


def _db_total(db_path, sql):
    conn = sqlite3.connect("file:" + db_path + "?mode=ro", uri=True)
    try:
        return conn.execute(sql).fetchone()[0]
    finally:
        conn.close()


class FlakyClient:
    """Returns a bad query once, then the correct stub query."""

    def __init__(self):
        self.calls = 0
        self.stub = StubLLMClient()

    def generate(self, question, schema=None, error=None, previous_sql=None):
        self.calls += 1
        if self.calls == 1:
            return "SELECT * FROM no_such_table"
        return self.stub.generate(question, schema, error=error, previous_sql=previous_sql)


class AlwaysBadClient:
    def generate(self, question, schema=None, error=None, previous_sql=None):
        return "SELECT * FROM no_such_table"


class DestructiveClient:
    def generate(self, question, schema=None, error=None, previous_sql=None):
        return "DELETE FROM boq_items"


# SQL generation: at least 6 question types

def test_total_cost_per_project():
    sql = STUB.generate("What is the total cost per project?", SCHEMA_TEXT)
    assert sql is not None
    assert "GROUP BY" in sql
    assert "quantity" in sql and "rate" in sql


def test_total_cost_single_project():
    sql = STUB.generate("What is the total cost of the Tampines project?", SCHEMA_TEXT)
    assert sql is not None
    assert "P01" in sql
    assert "SUM" in sql


def test_most_expensive_item():
    sql = STUB.generate("What is the most expensive BOQ item?", SCHEMA_TEXT)
    assert sql is not None
    assert "ORDER BY amount DESC LIMIT 1" in sql


def test_cheapest_item():
    sql = STUB.generate("What is the cheapest BOQ item?", SCHEMA_TEXT)
    assert sql is not None
    assert "ORDER BY amount ASC LIMIT 1" in sql


def test_count_by_trade():
    sql = STUB.generate("How many BOQ items are there by trade?", SCHEMA_TEXT)
    assert sql is not None
    assert "GROUP BY trade" in sql
    assert "COUNT(*)" in sql


def test_average_rate_for_concrete():
    sql = STUB.generate("What is the average rate for concrete?", SCHEMA_TEXT)
    assert sql is not None
    assert "AVG(rate)" in sql
    assert "concrete" in sql.lower()


def test_variations_by_status():
    sql = STUB.generate("What is the total variations amount by status?", SCHEMA_TEXT)
    assert sql is not None
    assert "variations" in sql
    assert "GROUP BY status" in sql


def test_list_approved_variations():
    sql = STUB.generate("List the approved variations.", SCHEMA_TEXT)
    assert sql is not None
    assert "Approved" in sql


def test_unknown_question_returns_none():
    assert STUB.generate("What is the meaning of life?", SCHEMA_TEXT) is None


# Validation

def test_validation_blocks_delete():
    ok, _ = validate_sql("DELETE FROM boq_items")
    assert ok is False


def test_validation_blocks_drop_and_update():
    ok, _ = validate_sql("DROP TABLE boq_items")
    assert ok is False
    ok, _ = validate_sql("UPDATE boq_items SET rate = 1")
    assert ok is False
    ok, _ = validate_sql("INSERT INTO boq_items VALUES (1, 'P01', 'Concrete', 'x', 'm3', 1, 1)")
    assert ok is False


def test_validation_blocks_multiple_statements():
    ok, _ = validate_sql("SELECT * FROM boq_items; DELETE FROM boq_items")
    assert ok is False


def test_validation_allows_select_and_with():
    ok, _ = validate_sql("SELECT * FROM boq_items")
    assert ok is True
    ok, _ = validate_sql("WITH t AS (SELECT * FROM boq_items) SELECT * FROM t")
    assert ok is True


# Retry loop

def test_retry_after_bad_query(db_path):
    result = ask(db_path, "What is the total cost per project?", client=FlakyClient())
    assert result["success"] is True
    assert result["attempts"] == 2
    assert result["row_count"] == 3
    assert "662,750" in result["answer"]


def test_retry_gives_up_after_three_attempts(db_path):
    result = ask(db_path, "What is the total cost per project?", client=AlwaysBadClient())
    assert result["success"] is False
    assert result["attempts"] == 3
    assert result["answer"] is None
    assert "no_such_table" in result["error"]
    assert result["sql"] is not None


def test_destructive_query_never_runs(db_path):
    before = _db_total(db_path, "SELECT COUNT(*) FROM boq_items")
    result = ask(db_path, "What is the total cost per project?", client=DestructiveClient())
    assert result["success"] is False
    assert result["attempts"] == 3
    after = _db_total(db_path, "SELECT COUNT(*) FROM boq_items")
    assert before == after == 54


def test_unknown_question_is_not_made_up(db_path):
    result = ask(db_path, "What is the meaning of life?")
    assert result["success"] is False
    assert result["answer"] is None
    assert result["sql"] is None


# End to end: correct numbers checked against the sample DB

def test_end_to_end_total_per_project(db_path):
    result = ask(db_path, "What is the total cost per project?")
    assert result["success"] is True
    assert result["row_count"] == 3
    totals = {row[0]: row[1] for row in result["rows"]}
    assert totals["Tampines Block 123 Residential"] == 662750.0
    assert totals["Jurong West Community Centre"] == 538554.0
    assert totals["Woodlands Primary School Extension"] == 419760.0
    assert "662,750" in result["answer"]


def test_end_to_end_single_project_total_matches_db(db_path):
    result = ask(db_path, "What is the total cost of the Tampines project?")
    expected = _db_total(db_path, "SELECT SUM(quantity * rate) FROM boq_items WHERE project_code = 'P01'")
    assert result["success"] is True
    assert result["rows"][0][0] == expected == 662750.0


def test_end_to_end_most_expensive_matches_db(db_path):
    result = ask(db_path, "What is the most expensive BOQ item?")
    expected = _db_total(db_path, "SELECT MAX(quantity * rate) FROM boq_items")
    assert result["success"] is True
    assert result["rows"][0][6] == expected == 107250.0
    assert "Ceramic floor tiles 300x300" in result["answer"]


def test_end_to_end_count_by_trade_sums_to_total(db_path):
    result = ask(db_path, "How many BOQ items are there by trade?")
    assert result["success"] is True
    counts = {row[0]: row[1] for row in result["rows"]}
    assert counts["Finishes"] == 11
    assert counts["Concrete"] == 10
    assert counts["Blockwork"] == 6
    assert sum(counts.values()) == 54


def test_end_to_end_average_rate_concrete(db_path):
    result = ask(db_path, "What is the average rate for concrete?")
    assert result["success"] is True
    assert result["rows"][0][0] == pytest.approx(179.0)
    assert "179" in result["answer"]


def test_end_to_end_variations_by_status(db_path):
    result = ask(db_path, "What is the total variations amount by status?")
    assert result["success"] is True
    totals = {row[0]: row[1] for row in result["rows"]}
    assert totals["Approved"] == 41900.0
    assert totals["Pending"] == 21800.0
    assert totals["Rejected"] == -11300.0


def test_end_to_end_list_jurong_items(db_path):
    result = ask(db_path, "List the BOQ items for the Jurong West project.")
    assert result["success"] is True
    assert result["row_count"] == 18


def test_end_to_end_answer_includes_sql_and_attempts(db_path):
    result = ask(db_path, "How many projects are there?")
    assert result["success"] is True
    assert result["sql"] is not None
    assert "SELECT" in result["sql"]
    assert result["attempts"] == 1
    assert result["row_count"] == 3


# DB build script

def test_build_sample_db_creates_54_items(tmp_path):
    db_path = str(tmp_path / "sample.db")
    projects, items, variations = build(db_path, os.path.join(REPO_ROOT, "data"))
    assert (projects, items, variations) == (3, 54, 9)
    assert _db_total(db_path, "SELECT COUNT(*) FROM boq_items") == 54


def test_run_query_is_read_only(db_path):
    columns, rows = run_query(db_path, "SELECT COUNT(*) AS n FROM projects")
    assert columns == ["n"]
    assert rows == [(3,)]
    with pytest.raises(ValueError):
        run_query(db_path, "DELETE FROM projects")


# CLI smoke tests

def test_cli_ask_and_examples():
    env = dict(os.environ)
    out = subprocess.run(
        [sys.executable, "-m", "analyst", "ask", "What is the total cost per project?"],
        cwd=REPO_ROOT, capture_output=True, text=True, env=env, timeout=30,
    )
    assert out.returncode == 0
    assert "662,750" in out.stdout
    assert "SQL used:" in out.stdout
    assert "Attempts: 1" in out.stdout
    out2 = subprocess.run(
        [sys.executable, "-m", "analyst", "examples"],
        cwd=REPO_ROOT, capture_output=True, text=True, env=env, timeout=30,
    )
    assert out2.returncode == 0
    assert "total cost per project" in out2.stdout.lower()
