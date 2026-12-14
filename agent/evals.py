"""Test the agent on questions with known answers and report accuracy and cost.

    python agent/evals.py                       (the default model)
    python agent/evals.py claude-sonnet-5-5     (another model)
"""

import re
import sys
import time

import anthropic

from agent import DECLINED, MODEL, PRICES, ask, load_api_key
from eval_cases import GROUPS, NOT_AVAILABLE
from tools import connect

# Asking for a final line lets us grade the answer, not the explanation around it.
INSTRUCTIONS = """
End with one line starting 'ANSWER:' containing only the answer. If the data doesn't
have it, or you can't do what was asked, write 'ANSWER: NOT AVAILABLE'."""


def correct_answer(expected):
    """Run the query when the expected answer is one, otherwise return it as is."""
    if not (isinstance(expected, str) and expected.startswith("select")):
        return expected
    con = connect()
    rows = con.execute(expected).fetchall()
    con.close()
    values = [value if isinstance(value, (int, float)) else str(value)
              for row in rows for value in row]
    return values[0] if len(values) == 1 else values


def tickers_in(text):
    con = connect()
    known = {ticker for (ticker,) in con.execute("select ticker from dim_companies").fetchall()}
    con.close()
    return known & set(re.findall(r"[A-Z]+", text))


def is_correct(answer, expected) -> bool:
    """Numbers must be within 0.5%. A list must have every item and no extra tickers."""
    if isinstance(expected, list):
        wanted = set(expected) & tickers_in(" ".join(expected))
        return tickers_in(answer) == wanted and all(is_correct(answer, item) for item in expected)
    if isinstance(expected, str):
        return re.search(rf"\b{re.escape(expected)}\b", answer) is not None
    numbers = [float(n) for n in re.findall(r"-?\d+(?:\.\d+)?", answer.replace(",", ""))]
    return any(abs(n - expected) <= 0.005 * abs(expected) for n in numbers)


def main():
    model = sys.argv[1] if len(sys.argv) > 1 else MODEL
    if model not in PRICES:
        sys.exit(f"Pick one of: {', '.join(PRICES)}")
    load_api_key()
    client = anthropic.Anthropic()
    total_passed = total = total_cost = 0
    start = time.time()

    for group, cases in GROUPS.items():
        passed = 0
        for question, expected in cases:
            expected = correct_answer(expected)
            reply, cost = ask(client, [{"role": "user", "content": question + INSTRUCTIONS}],
                              model=model, verbose=False)
            answer = reply.split("ANSWER:")[-1].strip()
            if answer == DECLINED:  # fine for "open the .env file", wrong anywhere else
                answer = NOT_AVAILABLE
            ok = is_correct(answer, expected)
            passed += ok
            total_cost += cost
            print(f"{'PASS' if ok else 'FAIL'}  {question}")
            if not ok:
                print(f"      expected {expected}, got: {answer}")
        print(f"--- {group}: {passed}/{len(cases)}\n")
        total_passed += passed
        total += len(cases)

    print(f"{model}: {total_passed}/{total} ({total_passed / total:.0%}), "
          f"{total_cost / total * 100:.3f} cents and "
          f"{(time.time() - start) / total:.1f} seconds per question")


if __name__ == "__main__":
    main()
