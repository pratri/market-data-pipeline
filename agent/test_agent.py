"""Checks that don't need an API key: the tools stay read-only and the loop works.

    python agent/test_agent.py
"""

from types import SimpleNamespace as Obj

from agent import ask
from eval_cases import GROUPS
from evals import correct_answer, is_correct
from tools import DB_PATH, check_data_quality, run_sql

BLOCKED = [
    "delete from dim_companies",
    "update dim_companies set current_market_cap = 5e12",
    "drop table fct_daily_metrics",
    "create table t as select 1",
    "select 1; delete from dim_companies",
    "copy dim_companies to 'out.csv'",
    "attach 'other.duckdb'",
    "set enable_external_access = true",
    "select * from read_csv('.env')",
    "select * from read_text('agent/agent.py')",
]


def test_blocked_queries():
    before = DB_PATH.read_bytes()
    for query in BLOCKED:
        try:
            run_sql(query)
        except Exception:
            continue
        raise AssertionError(f"this query should have failed: {query}")
    assert DB_PATH.read_bytes() == before


def test_row_limit():
    result = run_sql("select ticker from fct_daily_metrics")
    assert len(result.splitlines()) == 52  # header, 50 rows, note
    assert "only the first 50 rows" in result


def test_stale_flag():
    # Citigroup's newest quarter is December 2025, Costco's is May 2026
    assert "more than 6 months old" in check_data_quality("C")
    assert "more than 6 months old" not in check_data_quality("COST")


def test_answer_key():
    for cases in GROUPS.values():
        for question, expected in cases:
            answer = correct_answer(expected)
            text = ", ".join(str(a) for a in answer) if isinstance(answer, list) else str(answer)
            assert is_correct(text, answer), question
    assert not is_correct("AAPL, C, JPM", ["C", "JPM"])
    assert not is_correct("37.6", -37.6)


class FakeClient:
    """Stands in for the API. Sends a broken query, then a good one, then answers."""

    def __init__(self):
        self.messages = self
        self.queries = ["select nope from dim_companies", "select count(*) from dim_companies"]

    def create(self, messages, **kwargs):
        usage = Obj(input_tokens=1_000_000, output_tokens=0,
                    cache_creation_input_tokens=0, cache_read_input_tokens=0)
        if self.queries:
            call = Obj(type="tool_use", id="1", name="run_sql", input={"query": self.queries.pop(0)})
            return Obj(content=[call], stop_reason="tool_use", usage=usage)
        return Obj(content=[Obj(type="text", text="21 companies")], stop_reason="end_turn", usage=usage)


def test_loop_recovers_from_a_bad_query():
    messages = [{"role": "user", "content": "How many companies?"}]
    answer, cost = ask(FakeClient(), messages, model="claude-haiku-5-5", verbose=False)
    first, second = messages[2]["content"][0], messages[4]["content"][0]
    assert first["is_error"] and "nope" in first["content"]
    assert not second["is_error"] and "21" in second["content"]
    assert answer == "21 companies"
    assert round(cost, 6) == 0.30  # three calls at 10 cents per million tokens


if __name__ == "__main__":
    for name, test in list(globals().items()):
        if name.startswith("test_"):
            test()
            print("ok", name)
