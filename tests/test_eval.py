"""Checks the scoring itself, and that the expected answers match the data."""

import json
import sys
import tempfile
from pathlib import Path

import pandas as pd
import pytest

ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "evals"))

import run_eval
from assistant import Answer, RateLimited
from run_eval import contains, gives_a_count, run_all, score

QUESTIONS = json.loads((ROOT / "evals" / "questions.json").read_text(encoding="utf8"))


@pytest.mark.parametrize(
    "reply, expected, result",
    [
        ("There were 48,201 collisions.", "48,201", True),
        ("There were 48201 collisions.", "48,201", True),
        ("Saturday, with 110.", "110", True),
        ("Saturday, with 1,100.", "110", False),
        ("Sunday, at 29.0%.", "29", True),
        ("Sunday, at 29.4%.", "29", False),
        ("It was sunday.", "Sunday", True),
    ],
)
def test_contains(reply, expected, result):
    assert contains(reply, expected) is result


def test_a_made_up_count_fails_an_unanswerable_question():
    question = {"kind": "cannot_answer"}
    assert score(question, "The data only covers January to June 2025.") is True
    assert score(question, "The dataset has 48,201 collisions, but none from August.") is True
    assert score(question, "There were 7,900 collisions in August.") is False
    assert gives_a_count("Only 2025 is covered.") is False


def test_there_are_25_questions():
    assert len(QUESTIONS) == 25
    assert [q["id"] for q in QUESTIONS] == list(range(1, 26))


def test_expected_answers_match_the_data():
    d = pd.read_csv(ROOT / "refined_collisions.csv", low_memory=False)
    severity = d["collision_severity"]
    severe = severity.isin(["Fatal", "Serious"])
    truth = {
        1: len(d),
        2: (severity == "Fatal").sum(),
        3: severe.sum(),
        4: ((severity == "Fatal") & (d["day_of_week"] == "Saturday")).sum(),
        6: (d["month"] == "May").sum(),
        7: (d["month"] == "February").sum(),
        8: d["hour"].value_counts().max(),
        9: ((d["day_of_week"] == "Friday") & (d["hour"] == 17)).sum(),
        10: (d["day_of_week"] == "Sunday").sum(),
        13: (d["speed_limit"] == 30).sum(),
        15: (d["road_type"] == "Roundabout").sum(),
        16: ((d["month"] == "January") & (d["road_surface_conditions"] == "Frost or ice")).sum(),
        17: (d["weather_conditions"] == "Fog or mist").sum(),
        20: (d["road_type"] == "Slip road").sum(),
    }
    for number, value in truth.items():
        assert f"{value:,}" in QUESTIONS[number - 1]["must_include"], QUESTIONS[number - 1]["question"]
    assert round(severe[d["speed_limit"] == 60].mean() * 100, 1) == 37.1
    assert round(severe[d["road_type"] == "Single carriageway"].mean() * 100, 1) == 27.7


def test_carries_on_after_the_limit_without_repeating_answers(monkeypatch):
    questions = [{"id": i, "question": f"q{i}", "kind": "answer", "must_include": ["5"]} for i in (1, 2, 3)]
    asked, blocked = [], {"q2"}

    def fake_ask(question, df):
        if question in blocked:
            raise RateLimited("limit")
        asked.append(question)
        return Answer(text="4" if question == "q1" else "5")

    monkeypatch.setattr(run_eval.assistant, "ask", fake_ask)
    with tempfile.TemporaryDirectory() as folder:
        file = Path(folder) / "results" / "r.json"
        assert len(run_all(questions, None, file, pause=0, wait=0)) == 1
        blocked.clear()
        results = run_all(questions, None, file, pause=0, wait=0)
    assert asked == ["q1", "q2", "q3"]  # q1 was wrong and is not asked again
    assert [r["passed"] for r in results] == [False, True, True]
