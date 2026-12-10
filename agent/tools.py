"""The two tools the agent can call, plus their descriptions for the API."""

import pathlib

import duckdb

DB_PATH = pathlib.Path(__file__).resolve().parent / "market.duckdb"
MAX_ROWS = 50


def connect():
    # read_only blocks writes. Turning off external access stops a query
    # like read_csv('.env') from reading other files on this machine.
    return duckdb.connect(str(DB_PATH), read_only=True,
                          config={"enable_external_access": False})


def run_sql(query: str) -> str:
    """Run one SELECT and return the rows as text."""
    con = connect()
    try:
        statements = con.extract_statements(query)
        if len(statements) != 1 or statements[0].type != duckdb.StatementType.SELECT:
            raise ValueError("Only a single SELECT query is allowed.")
        result = con.execute(query)
        columns = [c[0] for c in result.description]
        rows = result.fetchmany(MAX_ROWS + 1)
    finally:
        con.close()

    lines = [" | ".join(columns)]
    lines += [" | ".join(str(v) for v in row) for row in rows[:MAX_ROWS]]
    if len(rows) > MAX_ROWS:
        lines.append(f"(only the first {MAX_ROWS} rows are shown)")
    if not rows:
        lines.append("(no rows)")
    return "\n".join(lines)


def check_data_quality(ticker: str) -> str:
    """Explain anything missing or suspicious about one company's data."""
    con = connect()
    try:
        company = con.execute(
            """select revenue_metric_applicable, insufficient_revenue_history,
                      has_stale_fundamentals, latest_period_end, total_quarters,
                      quarters_with_revenue
               from dim_companies where ticker = ?""", [ticker.upper()]).fetchone()
        if company is None:
            return f"{ticker} is not in the dataset."
        latest = con.execute(
            """select trade_date, market_cap, pe_ratio, price_to_sales
               from fct_daily_metrics where ticker = ?
               order by trade_date desc limit 1""", [ticker.upper()]).fetchone()
    finally:
        con.close()

    revenue_ok, short_history, stale, period_end, quarters, with_revenue = company
    day, market_cap, pe, ps = latest
    notes = [f"Latest quarter ended {period_end}. "
             f"{with_revenue} of {quarters} quarters have revenue."]
    if not revenue_ok:
        notes.append("Bank or broker: revenue ratios like price-to-sales are left empty on purpose.")
    if short_history:
        notes.append("Fewer than 4 quarters of revenue.")
    if stale:
        notes.append("Fundamentals are more than 6 months old.")
    if market_cap is None:
        notes.append(f"No market cap on {day} because there is no usable share count.")
    if pe is None:
        notes.append(f"No P/E on {day}: negative earnings, no market cap, or fewer than 4 quarters in a row.")
    if ps is None and revenue_ok:
        notes.append(f"No price-to-sales on {day}.")
    return "\n".join(notes)


# What the model sees. It picks a tool based on these descriptions.
TOOLS = [
    {
        "name": "run_sql",
        "description": "Run one read-only SELECT query (DuckDB SQL) against the market data. "
                       "Use it for any number you report.",
        "strict": True,
        "input_schema": {
            "type": "object",
            "properties": {"query": {"type": "string", "description": "The SELECT query."}},
            "required": ["query"],
            "additionalProperties": False,
        },
    },
    {
        "name": "check_data_quality",
        "description": "Find out why a company's data is missing, empty or stale. "
                       "Use it when a query returns null or the user asks about reliability.",
        "strict": True,
        "input_schema": {
            "type": "object",
            "properties": {"ticker": {"type": "string", "description": "Stock ticker, e.g. AAPL."}},
            "required": ["ticker"],
            "additionalProperties": False,
        },
    },
]

FUNCTIONS = {"run_sql": run_sql, "check_data_quality": check_data_quality}
