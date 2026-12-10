"""Test the agent on questions with known answers and report accuracy.

    python agent/evals.py
"""

import re

import anthropic

from agent import MODEL, ask, load_api_key

# (question, expected). A number must be within 0.5%, text must appear in the answer.
# The two revenue figures match the companies' own reports.
CASES = [
    ("What was Apple's revenue, in billions, for the quarter ended 2025-06-28?", 94.036),
    ("What was Nvidia's revenue, in billions, for the quarter ended 2025-07-27?", 46.743),
    ("How many companies are in the dataset?", 21),
    ("Which ticker has the largest market cap on the latest date?", "NVDA"),
    ("What was Microsoft's closing price on the latest date?", 492.44),
    ("Which Technology company has the highest P/E ratio on the latest date? Give the ticker.", "NOW"),
    ("What is the Technology sector's cap-weighted P/E on the latest date?", 31.14),
    ("What was AAPL's highest split-adjusted closing price? Give the price.", 340.08),
    ("Which ticker had the highest single-day trading volume?", "NVDA"),
    ("Which companies have price-to-sales left empty because they are banks? Give tickers.", ["C", "JPM"]),
]


def is_correct(answer: str, expected) -> bool:
    if isinstance(expected, list):
        return all(is_correct(answer, item) for item in expected)
    if isinstance(expected, str):
        return re.search(rf"\b{expected}\b", answer) is not None
    numbers = [float(n) for n in re.findall(r"\d+(?:\.\d+)?", answer.replace(",", ""))]
    return any(abs(n - expected) <= 0.005 * expected for n in numbers)


def main():
    load_api_key()
    client = anthropic.Anthropic()
    passed = 0

    for question, expected in CASES:
        # ask for a final line so we grade the answer, not the explanation around it
        prompt = question + "\nEnd with one line starting 'ANSWER:' containing only the answer."
        reply = ask(client, [{"role": "user", "content": prompt}], verbose=False)
        answer = reply.split("ANSWER:")[-1].strip()
        ok = is_correct(answer, expected)
        passed += ok
        print(f"{'PASS' if ok else 'FAIL'}  {question}")
        if not ok:
            print(f"      expected {expected}, got: {answer}")

    print(f"\nAccuracy: {passed}/{len(CASES)} ({passed / len(CASES):.0%}) with {MODEL}")


if __name__ == "__main__":
    main()
