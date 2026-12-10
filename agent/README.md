# Market data agent

Ask the pipeline's data questions in plain English. The model writes SQL, runs it
against a local DuckDB copy of the dbt models, and answers from the results.

## Run

From the repo folder:

    venv\Scripts\python.exe -m pip install -r agent\requirements.txt
    venv\Scripts\python.exe agent\build_db.py
    venv\Scripts\python.exe agent\agent.py
    venv\Scripts\python.exe agent\evals.py

It needs `ANTHROPIC_API_KEY`, either in the environment or as a line in `.env`.

## How it works

1. `build_db.py` runs the dbt SQL on DuckDB over the sample data in `tests/fixtures/`
   (21 companies) and saves the final tables to `agent/market.duckdb`.
2. `agent.py` sends your question, the table layout and two tool descriptions to the model.
3. While the reply's `stop_reason` is `tool_use`, it runs the requested tools, appends
   the results to the conversation and calls the model again.
4. `evals.py` asks 10 questions with known answers and prints the accuracy.

The tools, in `tools.py`:

- `run_sql`: one SELECT only, read-only connection, no access to other files, 50 row limit.
- `check_data_quality`: explains why a company's numbers are missing or stale.
