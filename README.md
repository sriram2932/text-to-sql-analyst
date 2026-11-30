# Text to SQL Analyst

I spend a lot of time in BOQs, so I built a small tool that answers plain English questions about one. Ask it a question, it writes the SQL, runs it, and gives you the answer plus the query it used. If the query errors, the error goes back for a retry, up to 3 attempts. If it still fails, it says so plainly. It never makes up an answer.

## What it does

- Ask in plain English: `python -m analyst ask "What is the total cost per project?"`
- It shows the answer, the exact SQL used, the number of rows, and the attempt count. The SQL is always shown.
- It only runs read only queries. Only SELECT or WITH, one statement, no write, delete, drop, update, or insert keywords. The database is opened read only too.
- If a query errors, it tries a repaired query. Max 3 attempts.
- `python -m analyst examples` lists questions it can handle.

## What the demo actually uses

Be clear about this. By default there is no real LLM here. The default client is a deterministic local stub in `analyst/llm_client.py`. It matches your question against a small set of patterns and fills in a SQL template using the schema. It only handles questions that match its patterns, for example total cost per project, most expensive item, count by trade, variations by status, and average rate. A real LLM would handle free form questions. The stub does not. If you ask something outside its patterns, it says it cannot turn that question into SQL instead of guessing.

There is also an optional OpenAI compatible client in the same file. Set `LLM_BASE_URL`, `LLM_API_KEY`, and `LLM_MODEL` to use it. No key is committed anywhere, and no key is needed to run the demo. The stub is the default when those vars are not set.

## Sample data

The database is sample data I made up to follow realistic Singapore construction patterns. It is not from a real project or a real client. Treat it as practice data.

- 3 sample projects: Tampines Block 123 Residential, Jurong West Community Centre, and Woodlands Primary School Extension.
- 54 BOQ rows across concrete, reinforcement, formwork, blockwork, finishes, and M&E.
- 9 variations, with Approved, Pending, and Rejected statuses.
- Tables: `projects`, `boq_items` (project, trade, description, unit, quantity, rate), and `variations` (project, description, amount, status). A BOQ item has no stored amount. Amount is quantity times rate.

The CSVs live in `data/`. The database is built from them.

## How to run it

You need Python 3.10 or newer. There are no runtime dependencies, only the standard library.

Build the sample database:

```bash
python scripts/build_sample_db.py
```

That prints:

```text
Built data/sample.db
Projects: 3
BOQ items: 54
Variations: 9
```

Ask a question:

```bash
python -m analyst ask "What is the total cost per project?"
```

That prints:

```text
Tampines Block 123 Residential: SGD 662,750.00
Jurong West Community Centre: SGD 538,554.00
Woodlands Primary School Extension: SGD 419,760.00

SQL used: SELECT p.name AS project_name, SUM(b.quantity * b.rate) AS total_cost FROM boq_items b JOIN projects p ON p.project_code = b.project_code GROUP BY p.name ORDER BY total_cost DESC
Rows: 3
Attempts: 1
```

More examples:

```bash
python -m analyst ask "What is the most expensive BOQ item?"
python -m analyst ask "How many BOQ items are there by trade?"
python -m analyst ask "What is the average rate for concrete?"
python -m analyst ask "What is the total variations amount by status?"
python -m analyst examples
```

The most expensive item is Ceramic floor tiles 300x300 at SGD 107,250.00. The average rate for concrete is SGD 179.00. Approved variations total SGD 41,900.00.

## How the retry works

1. The client writes a query from your question.
2. The query is checked by `analyst/safety.py`. If it fails validation, that counts as an attempt and the reason goes back to the client.
3. If it passes, it runs on a read only connection.
4. If it errors, the error message goes back to the client, which tries a repaired query.
5. After 3 attempts it stops and returns the last error and the last query tried. It does not invent an answer.

## Run the tests

```bash
pip install -r requirements-dev.txt
python -m pytest tests/ -v
```

28 tests, covering SQL generation for 8 question types, validation blocking destructive queries, retry after a bad query, giving up after 3 attempts, and end to end answers with numbers checked against the sample database.

## Scope, honestly

This is a portfolio demo, not a production analyst. The stub only handles its patterns, the database is 54 sample rows, and there is no real LLM call unless you plug one in with your own key. The safety check, the retry loop, and the habit of showing the SQL are real, and they are the point: you can see exactly what was asked, what ran, and what came back.
