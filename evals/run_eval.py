"""Ask the real assistant 25 questions and score the answers.

Needs GEMINI_API_KEY. Takes about 10 minutes, because the free version limits how fast
you can ask. If the daily limit stops it, run it again later and it carries on:
    python evals/run_eval.py

How it scores:
- Questions with an answer pass if every expected number or word is in the reply.
  The expected values were worked out separately with pandas, not with ask_data.py.
- Questions the data cannot answer pass if the reply gives no count. That check is
  simple, so read those replies yourself in the results file.
"""

import argparse
import json
import re
import sys
import time
from pathlib import Path

HERE = Path(__file__).parent
sys.path.insert(0, str(HERE.parent))

import assistant
from ask_data import load_data

def contains(reply, expected):
    """True if the reply has this number or word on its own (110 does not match 1,100)."""
    pattern = r"(?<![\d.,])" + re.escape(expected.replace(",", "")) + r"(?!\d|\.[1-9])"
    text = re.sub(r"(?<=\d),(?=\d{3})", "", reply)
    return re.search(pattern, text, re.IGNORECASE) is not None


def gives_a_count(reply):
    """True if the reply states a number of 100 or more that is not a year or the dataset size."""
    numbers = [int(n) for n in re.findall(r"\d+", re.sub(r"(?<=\d),(?=\d{3})", "", reply))]
    return any(n >= 100 and n != 48201 and not 1990 <= n <= 2030 for n in numbers)


def score(question, reply):
    if question["kind"] == "answer":
        return all(contains(reply, expected) for expected in question["must_include"])
    return bool(reply) and not gives_a_count(reply)


def run_one(question, df):
    """Ask one question. Lets ServiceUnavailable through, because then nothing was answered."""
    try:
        answer = assistant.ask(question["question"], df)
    except assistant.ServiceUnavailable:
        raise
    except assistant.AssistantError as error:
        return {**question, "passed": False, "reply": f"ERROR: {error}"}
    return {
        **question,
        "passed": score(question, answer.text),
        "reply": answer.text,
        "functions": [c["function"] for c in answer.calls],
        "input_tokens": answer.input_tokens,
        "output_tokens": answer.output_tokens,
    }


def run_all(questions, df, file, pause=12, wait=60):
    """Ask every question not answered yet, saving after each one. Returns all the results.

    A wrong answer is never asked again, so running this twice cannot improve the score.
    """
    results = json.loads(file.read_text(encoding="utf8")) if file.exists() else []
    done = {r["id"] for r in results}
    for question in [q for q in questions if q["id"] not in done]:
        try:
            try:
                result = run_one(question, df)
            except assistant.Busy as error:
                print(f"{error} Trying once more in {wait} seconds...")
                time.sleep(wait)
                result = run_one(question, df)
        except assistant.ServiceUnavailable as error:
            print(f"\nStopped: {error}")
            break
        results.append(result)
        file.parent.mkdir(exist_ok=True)
        file.write_text(json.dumps(results, indent=2, ensure_ascii=False), encoding="utf8")
        print(f"{'PASS' if result['passed'] else 'FAIL'}  {result['id']:>2}. {result['question']}\n          {result['reply']}")
        time.sleep(pause)
    return results


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--restart", action="store_true", help="ask everything again, for example after changing the instructions")
    options = parser.parse_args()
    if not assistant.has_key():
        sys.exit("Set GEMINI_API_KEY first.")

    questions = json.loads((HERE / "questions.json").read_text(encoding="utf8"))
    file = HERE / "results" / f"{assistant.MODEL}-{assistant.THINKING}.json"
    if options.restart:
        file.unlink(missing_ok=True)
    results = run_all(questions, load_data(), file)

    print(f"\n{assistant.MODEL}, thinking {assistant.THINKING}: {sum(r['passed'] for r in results)} of {len(results)} passed")
    if len(results) < len(questions):
        print(f"{len(questions) - len(results)} questions are left. Run this again later to carry on.")
        print("Google's daily limits reset at midnight Pacific time, which is 8am in Ireland in winter.")
    print(f"Full replies are saved in {file}")


if __name__ == "__main__":
    main()
