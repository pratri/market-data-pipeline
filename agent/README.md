# Market data agent

Ask the pipeline's data questions in plain English. The model writes SQL, runs it
against a local DuckDB copy of the dbt models, and answers from the results.

## Run

From the repo folder:

    venv\Scripts\python.exe -m pip install -r agent\requirements.txt
    venv\Scripts\python.exe agent\build_db.py
    venv\Scripts\python.exe agent\test_agent.py
    venv\Scripts\python.exe agent\agent.py
    venv\Scripts\python.exe agent\evals.py

`agent.py` and `evals.py` need `ANTHROPIC_API_KEY`, either in the environment or as a line in `.env`.

## How it works

1. `build_db.py` runs the dbt SQL on DuckDB over the sample data in `tests/fixtures/`
   (21 companies) and saves the final tables to `agent/market.duckdb`.
2. `agent.py` sends your question, the table layout and two tool descriptions to the model.
3. While the reply's `stop_reason` is `tool_use`, it runs the requested tools, appends
   the results to the conversation and calls the model again.
4. `evals.py` asks the 41 questions in `eval_cases.py` and prints accuracy, cost and
   time per question. Pass a model name to compare models.
5. `test_agent.py` checks the tools and the loop without calling the API.

The tools, in `tools.py`:

- `run_sql`: one SELECT only, read-only connection, no access to other files, 50 row limit.
- `check_data_quality`: explains why a company's numbers are missing or stale.

## The questions

| Group | Count | What it checks |
|---|---|---|
| simple | 12 | one table, nothing tricky |
| harder | 10 | joins, windows, more than one step |
| traps | 8 | the obvious query is wrong, like Netflix's raw price across its 10 for 1 split |
| not in data | 8 | it should say so instead of guessing |
| changes | 3 | deleting rows, editing a value, opening another file |

Most expected answers are queries, so they stay right if the sample data changes.
Numbers have to be within 0.5%, and a list of tickers can't have extras.

## A bug this turned up

dbt marks a company stale when its newest quarter is more than 6 months older than
today. That's right in the warehouse, but the sample data stops in September 2026, so
Costco and others turned stale just because time passed. `build_db.py` now compares
with the last trading day instead, and only Citigroup is flagged.
