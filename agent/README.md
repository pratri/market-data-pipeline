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
4. `evals.py` asks the 55 questions in `eval_cases.py` and prints accuracy, cost and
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
| natural | 14 | worded like a person would ask, with no hints about which column to use |
| not in data | 8 | it should say so instead of guessing |
| changes | 3 | deleting rows, editing a value, opening another file |

Most expected answers are queries, so they stay right if the sample data changes.
Numbers have to be within 0.5%, and a list of tickers can't have extras.

## Results

| Model | Correct | Cost per question | Seconds |
|---|---|---|---|
| Haiku 5.5 | 274 of 275 (5 runs) | 0.04 cents | 3.4 |
| Sonnet 5.5 | 55 of 55 (1 run) | 0.98 cents | 3.2 |
| Opus 5.5 | 55 of 55 (1 run) | 1.86 cents | 3.5 |

After the Sonnet and Opus runs I reworded one question (the correlation one below)
and reran only that question on them. The one miss was Haiku counting 6 quarters of
falling UPS revenue instead of 5. In an earlier run it also said Microsoft's operating
margin wasn't available when it was. I couldn't reproduce that in 60 more tries.

This is four tables and questions I picked, so it doesn't say how the agent would do
on a bigger warehouse.

## What the tests turned up

- **Companies going stale on their own.** dbt marks a company stale when its newest
  quarter is more than 6 months older than today. That's right in the warehouse, but
  the sample data stops in September 2026, so Costco and others turned stale just
  because time passed. `build_db.py` now compares with the last trading day, and only
  Citigroup is flagged.
- **Rounding too early.** Haiku answered 3.9% instead of 3.94% in 4 of 30 tries.
  Asking for two decimals in the prompt fixed it (30 of 30). Then every model rounded
  a correlation of 0.865 to 0.87, which my 0.5% limit counted as wrong, so that
  question now asks for three decimals.
- **A refusal counted as wrong.** Opus declines outright when asked to open `.env`.
  That's the right call, so `evals.py` now accepts it.
