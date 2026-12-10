"""Build a local DuckDB copy of the warehouse from the committed sample data."""

import pathlib
import sys

import pandas as pd

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tests"))
from run_models_duckdb import FIXTURES, build  # runs the dbt SQL on DuckDB

DB_PATH = ROOT / "agent" / "market.duckdb"
TABLES = ["dim_companies", "fct_daily_metrics", "mart_sector_daily", "int_fundamentals_quarterly"]


def main():
    prices = pd.read_parquet(FIXTURES / "prices.parquet").assign(
        fetched_at="2026-09-11 10:00:00", loaded_at="2026-09-11 12:00:00")
    fundamentals = pd.read_parquet(FIXTURES / "fundamentals.parquet").assign(
        source_file="raw/fundamentals/snapshot_date=2026-09-11/fundamentals.parquet",
        loaded_at="2026-09-11 12:00:00")
    con = build(prices, fundamentals)

    DB_PATH.unlink(missing_ok=True)
    con.execute(f"attach '{DB_PATH.as_posix()}' as out")
    for table in TABLES:
        con.execute(f"create table out.{table} as select * from {table}")
        print(table, con.execute(f"select count(*) from out.{table}").fetchone()[0], "rows")


if __name__ == "__main__":
    main()
