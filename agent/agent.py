"""Ask questions about the market data in plain English.

    python agent/agent.py                      (chat)
    python agent/agent.py "your question"      (one answer)
"""

import os
import pathlib
import sys

import anthropic

from tools import DB_PATH, FUNCTIONS, TOOLS, connect

MODEL = "claude-haiku-5-5"  # the cheapest one
# dollars per million tokens: input, output, cached input
PRICES = {
    "claude-haiku-5-5": (0.10, 0.50, 0.01),
    "claude-sonnet-5-5": (2.00, 10.00, 0.10),
    "claude-opus-5-5": (4.00, 20.00, 0.20),
}
MAX_TURNS = 10  # so a confused model can't loop forever
DECLINED = "The model declined to answer that."


def load_api_key():
    """Use ANTHROPIC_API_KEY, or read that line from the repo's .env file."""
    env_file = pathlib.Path(__file__).resolve().parent.parent / ".env"
    if "ANTHROPIC_API_KEY" not in os.environ and env_file.exists():
        for line in env_file.read_text(encoding="utf-8-sig").splitlines():
            if line.startswith("ANTHROPIC_API_KEY="):
                os.environ["ANTHROPIC_API_KEY"] = line.split("=", 1)[1].strip().strip("\"'")
    if not os.environ.get("ANTHROPIC_API_KEY"):
        sys.exit("No API key. Add ANTHROPIC_API_KEY=... to the .env file in the repo folder.")


def system_prompt():
    """Instructions plus the table layout, so the model can write correct SQL."""
    con = connect()
    tables = []
    for (table,) in con.execute("show tables").fetchall():
        columns = con.execute(f"describe {table}").fetchall()
        tables.append(f"{table}: " + ", ".join(f"{c[0]} {c[1]}" for c in columns))
    first, last = con.execute("select min(trade_date), max(trade_date) from fct_daily_metrics").fetchone()
    con.close()

    return f"""You answer questions about 21 large US companies using a DuckDB database.
Daily prices run from {first} to {last}. "Latest" or "current" means {last}.

Tables:
{chr(10).join(tables)}

Notes:
- fct_daily_metrics: one row per company per trading day. Ratios use fundamentals
  that were already filed on that day.
- int_fundamentals_quarterly: one row per company per quarter. Dollar values are in USD.
- dim_companies: one row per company. mart_sector_daily: one row per sector per day.
- close_price is the price actually traded; split_adjusted_close_price accounts for splits,
  so use it to compare prices over time.

Get every number from a query, never from memory. If the data can't answer the
question, say so. Give percents and ratios to two decimals. Keep answers short."""


def price(usage, model):
    """Dollar cost of one API call. Writing to the cache costs 1.25x input."""
    input_price, output_price, cached_price = PRICES[model]
    return (usage.input_tokens * input_price
            + (usage.cache_creation_input_tokens or 0) * input_price * 1.25
            + (usage.cache_read_input_tokens or 0) * cached_price
            + usage.output_tokens * output_price) / 1_000_000


def ask(client, messages, model=MODEL, verbose=True):
    """The agent loop: call the model, run the tools it asks for, repeat.

    Returns the answer and what it cost in dollars.
    """
    system = system_prompt()
    cost = 0

    for _ in range(MAX_TURNS):
        response = client.messages.create(
            model=model,
            max_tokens=16000,
            system=system,
            tools=TOOLS,
            messages=messages,
            output_config={"effort": "low"},  # cheaper and faster, enough for SQL
            # reuse the unchanged start of the conversation at a lower price
            cache_control={"type": "ephemeral"},
        )
        # the API keeps no memory, so we send the whole history every time
        messages.append({"role": "assistant", "content": response.content})
        cost += price(response.usage, model)

        if response.stop_reason != "tool_use":
            break

        # run each requested tool and send all the results back together
        results = []
        for block in response.content:
            if block.type != "tool_use":
                continue
            if verbose:
                print(f"  [{block.name}] {' '.join(str(v) for v in block.input.values())}")
            try:
                output, failed = FUNCTIONS[block.name](**block.input), False
            except Exception as error:
                # give the model the error so it can fix its query
                output, failed = f"Error: {error}", True
            results.append({"type": "tool_result", "tool_use_id": block.id,
                            "content": output, "is_error": failed})
        messages.append({"role": "user", "content": results})
    else:
        return "Stopped: too many tool calls.", cost

    if response.stop_reason == "refusal":
        return DECLINED, cost
    return "".join(block.text for block in response.content if block.type == "text"), cost


def show(client, messages):
    answer, cost = ask(client, messages)
    print(f"\n{answer}\n  ({cost * 100:.3f} cents)")


def main():
    if not DB_PATH.exists():
        sys.exit("No database yet. Run: python agent/build_db.py")
    load_api_key()
    client = anthropic.Anthropic()

    if len(sys.argv) > 1:
        show(client, [{"role": "user", "content": " ".join(sys.argv[1:])}])
        return

    print("Ask about the market data. Press Enter on an empty line to quit.")
    messages = []  # kept between questions so follow-ups work
    while question := input("\n> ").strip():
        messages.append({"role": "user", "content": question})
        show(client, messages)


if __name__ == "__main__":
    main()
