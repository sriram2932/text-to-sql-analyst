"""LLM client for the Text to SQL Analyst.

There are two clients here.

StubLLMClient is the default. It is deterministic and local. It
matches the question against a small set of patterns and fills in a
SQL template using the schema. It does not call any LLM, and it does
not pretend to. It only handles questions that match its patterns.
A real LLM would handle free form questions. The stub does not.

OpenAICompatibleClient is optional. It posts to an OpenAI compatible
endpoint set by env vars. It is only used when LLM_BASE_URL is set.
No key is ever committed, and no key is needed to run the demo.
"""

import json
import os
import urllib.request

SCHEMA_TEXT = """Tables:
projects(project_code, name, type, start_date, status)
boq_items(id, project_code, trade, description, unit, quantity, rate)
variations(id, project_code, description, amount, status)
Notes: boq_items has no amount column. Amount is quantity * rate.
Trades: Concrete, Reinforcement, Formwork, Blockwork, Finishes, M&E.
Project codes: P01 Tampines Block 123 Residential, P02 Jurong West Community Centre, P03 Woodlands Primary School Extension.
Variation statuses: Approved, Pending, Rejected.
"""

EXAMPLE_QUESTIONS = [
    "What is the total cost per project?",
    "What is the total cost of the Tampines project?",
    "What is the most expensive BOQ item?",
    "What is the cheapest BOQ item?",
    "How many BOQ items are there by trade?",
    "What is the average rate for concrete?",
    "What is the total variations amount by status?",
    "List the approved variations.",
    "List the BOQ items for the Jurong West project.",
    "How many projects are there?",
]

_PROJECTS = {
    "tampines": "P01",
    "p01": "P01",
    "jurong": "P02",
    "p02": "P02",
    "woodlands": "P03",
    "p03": "P03",
}

_TRADES = ["concrete", "reinforcement", "formwork", "blockwork", "finishes", "m&e"]

_STATUSES = ["approved", "pending", "rejected"]


def _project_code(question):
    lowered = question.lower()
    for key, code in _PROJECTS.items():
        if key in lowered:
            return code
    return None


def _trade(question):
    lowered = question.lower()
    for trade in _TRADES:
        if trade in lowered:
            return trade
    return None


def _status(question):
    lowered = question.lower()
    for status in _STATUSES:
        if status in lowered:
            return status
    return None


def _money_column():
    return "quantity * rate"


class StubLLMClient:
    """Deterministic local stub. Pattern matching plus SQL templates."""

    def generate(self, question, schema=None, error=None, previous_sql=None):
        lowered = question.lower().strip()
        if not lowered:
            return None
        if error is not None:
            return self._repair(lowered, previous_sql)
        return self._pattern(lowered)

    def _pattern(self, lowered):
        code = _project_code(lowered)
        trade = _trade(lowered)
        status = _status(lowered)

        if "variation" in lowered:
            if "total" in lowered or "sum" in lowered or "how much" in lowered:
                if status:
                    return (
                        "SELECT status, SUM(amount) AS total_amount FROM variations "
                        "WHERE status = '" + status.capitalize() + "' GROUP BY status"
                    )
                if code:
                    return (
                        "SELECT project_code, SUM(amount) AS total_amount FROM variations "
                        "WHERE project_code = '" + code + "' GROUP BY project_code"
                    )
                return (
                    "SELECT status, SUM(amount) AS total_amount FROM variations "
                    "GROUP BY status ORDER BY status"
                )
            if status:
                return (
                    "SELECT project_code, description, amount, status FROM variations "
                    "WHERE status = '" + status.capitalize() + "' ORDER BY amount DESC"
                )
            if code:
                return (
                    "SELECT description, amount, status FROM variations "
                    "WHERE project_code = '" + code + "' ORDER BY amount DESC"
                )
            return (
                "SELECT status, COUNT(*) AS variation_count, SUM(amount) AS total_amount "
                "FROM variations GROUP BY status ORDER BY status"
            )

        if "most expensive" in lowered or "highest" in lowered or "largest item" in lowered or "biggest item" in lowered:
            return (
                "SELECT project_code, trade, description, unit, quantity, rate, "
                "quantity * rate AS amount FROM boq_items "
                "ORDER BY amount DESC LIMIT 1"
            )
        if "cheapest" in lowered or "lowest" in lowered or "smallest item" in lowered:
            return (
                "SELECT project_code, trade, description, unit, quantity, rate, "
                "quantity * rate AS amount FROM boq_items "
                "ORDER BY amount ASC LIMIT 1"
            )

        if ("count" in lowered or "how many" in lowered) and "trade" in lowered:
            return (
                "SELECT trade, COUNT(*) AS item_count FROM boq_items "
                "GROUP BY trade ORDER BY item_count DESC"
            )
        if "average" in lowered or "avg" in lowered:
            if trade:
                return (
                    "SELECT AVG(rate) AS average_rate FROM boq_items "
                    "WHERE LOWER(trade) = '" + trade + "'"
                )
            return "SELECT AVG(rate) AS average_rate FROM boq_items"

        if "total cost" in lowered or "total boq" in lowered or "how much does" in lowered or "how much is" in lowered:
            if "per project" in lowered or "each project" in lowered or "by project" in lowered:
                return (
                    "SELECT p.name AS project_name, SUM(b.quantity * b.rate) AS total_cost "
                    "FROM boq_items b JOIN projects p ON p.project_code = b.project_code "
                    "GROUP BY p.name ORDER BY total_cost DESC"
                )
            if code:
                return (
                    "SELECT SUM(quantity * rate) AS total_cost FROM boq_items "
                    "WHERE project_code = '" + code + "'"
                )
            return "SELECT SUM(quantity * rate) AS total_cost FROM boq_items"

        if "how many projects" in lowered or "list projects" in lowered or "list the projects" in lowered:
            return "SELECT project_code, name, type, status FROM projects ORDER BY project_code"

        if "how many" in lowered and ("item" in lowered or "boq" in lowered):
            return "SELECT COUNT(*) AS item_count FROM boq_items"

        if "list" in lowered or "show" in lowered or "what items" in lowered:
            if code:
                return (
                    "SELECT trade, description, unit, quantity, rate, "
                    "quantity * rate AS amount FROM boq_items "
                    "WHERE project_code = '" + code + "' ORDER BY amount DESC"
                )
            return (
                "SELECT project_code, trade, description, quantity * rate AS amount "
                "FROM boq_items ORDER BY amount DESC LIMIT 10"
            )

        if "total" in lowered and "project" in lowered:
            if code:
                return (
                    "SELECT SUM(quantity * rate) AS total_cost FROM boq_items "
                    "WHERE project_code = '" + code + "'"
                )
            return (
                "SELECT p.name AS project_name, SUM(b.quantity * b.rate) AS total_cost "
                "FROM boq_items b JOIN projects p ON p.project_code = b.project_code "
                "GROUP BY p.name ORDER BY total_cost DESC"
            )

        return None

    def _repair(self, lowered, previous_sql):
        """Try a simpler query after an error, never repeat the failed one."""
        fallback = None
        if "variation" in lowered:
            fallback = (
                "SELECT status, COUNT(*) AS variation_count, SUM(amount) AS total_amount "
                "FROM variations GROUP BY status ORDER BY status"
            )
        elif "most expensive" in lowered or "cheapest" in lowered:
            fallback = (
                "SELECT project_code, trade, description, quantity * rate AS amount "
                "FROM boq_items ORDER BY amount DESC LIMIT 5"
            )
        elif "total" in lowered:
            fallback = (
                "SELECT p.name AS project_name, SUM(b.quantity * b.rate) AS total_cost "
                "FROM boq_items b JOIN projects p ON p.project_code = b.project_code "
                "GROUP BY p.name ORDER BY total_cost DESC"
            )
        else:
            fallback = (
                "SELECT project_code, trade, description, quantity * rate AS amount "
                "FROM boq_items ORDER BY amount DESC LIMIT 5"
            )
        if previous_sql is not None and fallback.strip() == previous_sql.strip():
            return (
                "SELECT COUNT(*) AS item_count FROM boq_items"
            )
        return fallback


class OpenAICompatibleClient:
    """Optional client for an OpenAI compatible chat endpoint.

    Env vars: LLM_BASE_URL, LLM_API_KEY, LLM_MODEL.
    The base URL should be the API root, for example
    https://api.openai.com/v1. The client posts to /chat/completions.
    """

    def __init__(self, base_url=None, api_key=None, model=None):
        self.base_url = (base_url or os.environ.get("LLM_BASE_URL", "")).rstrip("/")
        self.api_key = api_key or os.environ.get("LLM_API_KEY", "")
        self.model = model or os.environ.get("LLM_MODEL", "gpt-4o-mini")
        if not self.base_url:
            raise RuntimeError("LLM_BASE_URL is not set.")

    def generate(self, question, schema=None, error=None, previous_sql=None):
        prompt = (
            "You write SQLite SELECT queries. Schema:\n"
            + (schema or SCHEMA_TEXT)
            + "\nQuestion: " + question + "\n"
            + "Return only the SQL, no explanation and no markdown fences.\n"
        )
        if error is not None:
            prompt += "The previous query failed with this error: " + error + "\n"
            if previous_sql:
                prompt += "Previous query: " + previous_sql + "\n"
            prompt += "Fix it and return only the corrected SQL.\n"
        body = json.dumps(
            {
                "model": self.model,
                "messages": [{"role": "user", "content": prompt}],
                "temperature": 0,
            }
        ).encode("utf-8")
        request = urllib.request.Request(
            self.base_url + "/chat/completions",
            data=body,
            headers={
                "Content-Type": "application/json",
                "Authorization": "Bearer " + self.api_key,
            },
            method="POST",
        )
        with urllib.request.urlopen(request, timeout=30) as response:
            payload = json.loads(response.read().decode("utf-8"))
        text = payload["choices"][0]["message"]["content"].strip()
        if text.startswith("```"):
            text = text.strip("`").strip()
            if text.lower().startswith("sql"):
                text = text[3:].strip()
        return text


def get_client():
    """Return the OpenAI compatible client if configured, else the stub."""
    if os.environ.get("LLM_BASE_URL"):
        return OpenAICompatibleClient()
    return StubLLMClient()
