"""These tests use a stand-in for Gemini, so they are free and need no account."""

import json
import sys
import threading
from datetime import date
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from types import SimpleNamespace as Obj

import pytest

sys.path.insert(0, str(Path(__file__).parent.parent))

import assistant
from ask_data import ALLOWED_COLUMNS, load_data
from assistant import AssistantError, Busy, DailyLimit, RateLimited, ServiceUnavailable, ask, build_system_prompt, build_tools


@pytest.fixture(scope="module")
def df():
    return load_data()


USAGE = Obj(total_input_tokens=10, total_output_tokens=3, total_thought_tokens=2)


def says(text):
    return Obj(status="completed", steps=[], output_text=text, usage=USAGE)


class Request:
    type = "function_call"

    def __init__(self, id, name, arguments):
        self.id, self.name, self.arguments = id, name, arguments

    def model_dump(self):
        return {"type": self.type, "id": self.id, "name": self.name, "arguments": self.arguments}


def wants(*calls, status="requires_action"):
    steps = [Request(f"id{i}", name, settings) for i, (name, settings) in enumerate(calls)]
    return Obj(status=status, steps=steps, output_text=None, usage=USAGE)


class FakeClient:
    """Gives prepared replies and remembers what it was sent."""

    def __init__(self, *replies):
        self.replies = list(replies)
        self.sent = []
        self.interactions = Obj(create=self.create)

    def create(self, **request):
        self.sent.append({**request, "input": list(request["input"])})
        reply = self.replies.pop(0) if len(self.replies) > 1 else self.replies[0]
        if isinstance(reply, Exception):
            raise reply
        return reply


FATAL = [{"column": "collision_severity", "value": "Fatal"}]


def test_runs_the_function_and_returns_the_answer(df):
    client = FakeClient(wants(("compare_groups", {"group_by": "day_of_week", "filters": FATAL})), says("Saturday, with 110."))
    answer = ask("Which day has the most fatal collisions?", df, client)
    assert answer.text == "Saturday, with 110."
    assert answer.calls[0]["result"]["Saturday"] == 110
    sent_back = client.sent[1]["input"][-1]
    assert sent_back["call_id"] == "id0"
    assert json.loads(sent_back["result"][0]["text"])["Saturday"] == 110
    assert client.sent[0]["store"] is False
    assert (answer.input_tokens, answer.output_tokens) == (20, 10)


def test_number_columns_accept_text_from_the_model(df):
    client = FakeClient(wants(("count_collisions", {"filters": [{"column": "hour", "value": "17"}]})), says("4,150."))
    assert ask("How many at 5pm?", df, client).calls[0]["result"] == 4150


def test_all_results_go_back_together(df):
    client = FakeClient(wants(("count_collisions", {"filters": []}), ("count_collisions", {"filters": FATAL})), says("ok"))
    ask("Compare", df, client)
    history = client.sent[1]["input"]
    assert [s["type"] for s in history] == ["user_input"] + ["function_call"] * 2 + ["function_result"] * 2
    assert [s["result"][0]["text"] for s in history[-2:]] == ["48201", "674"]


@pytest.mark.parametrize(
    "settings",
    [
        {"filters": [{"column": "day_of_week", "value": "Saterday"}]},
        {"filters": [{"column": "hour", "value": "five"}]},
        {"filters": [{"column": "driver_name", "value": "Bob"}]},
        {"filters": FATAL + [{"column": "collision_severity", "value": "Serious"}]},
        {"filters": [], "extra": 1},
    ],
)
def test_wrong_settings_are_reported_back_not_counted(df, settings):
    client = FakeClient(wants(("count_collisions", settings)), says("Sorry"))
    answer = ask("Question", df, client)
    assert client.sent[1]["input"][-1]["is_error"] is True
    assert answer.calls == []


@pytest.mark.parametrize("status", ["incomplete", "failed", "cancelled"])
def test_incomplete_replies_never_run_a_function(df, status, monkeypatch):
    monkeypatch.setattr(assistant, "run_function", lambda *a: pytest.fail("should not run"))
    with pytest.raises(AssistantError):
        ask("Question", df, FakeClient(wants(("count_collisions", {"filters": []}), status=status)))


def test_stops_after_too_many_rounds(df):
    client = FakeClient(wants(("count_collisions", {"filters": []})))
    with pytest.raises(AssistantError, match="too many steps"):
        ask("Question", df, client)
    assert len(client.sent) == assistant.MAX_ROUNDS


@pytest.mark.parametrize("question", ["", "   ", "x" * 301])
def test_bad_questions_are_never_sent(df, question):
    client = FakeClient(says("no"))
    with pytest.raises(AssistantError):
        ask(question, df, client)
    assert client.sent == []


def test_tools_only_offer_allowed_columns():
    for tool in build_tools():
        properties = tool["parameters"]["properties"]
        assert properties["filters"]["items"]["properties"]["column"]["enum"] == ALLOWED_COLUMNS
        assert tool["parameters"]["required"] == list(properties)


def test_instructions_are_identical_every_time(df):
    assert build_system_prompt(df) == build_system_prompt(df)
    assert "Raining no high winds" in build_system_prompt(df)


def test_missing_key_gives_a_clear_message(df, monkeypatch):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.delenv("GOOGLE_API_KEY", raising=False)
    with pytest.raises(ServiceUnavailable, match="not set up yet"):
        ask("Question", df)


@pytest.mark.parametrize(
    "status_code, expected",
    [(429, RateLimited), (400, ServiceUnavailable), (403, ServiceUnavailable), (500, Busy)],
)
def test_google_errors_become_clear_messages(df, status_code, expected):
    # A real error from Google's library, made the way the library makes it.
    response = Obj(status_code=status_code, request=None)
    problem = assistant.errors.APIError.generate(status_code, None, "secret detail", response)
    with pytest.raises(expected) as caught:
        ask("Question", df, FakeClient(problem))
    assert "secret detail" not in str(caught.value)


def test_a_long_wait_from_google_does_not_freeze_the_app(df, monkeypatch):
    # Uses Google's real library against a small local server that says "try again in an hour".
    calls = []

    class LimitReached(BaseHTTPRequestHandler):
        def do_POST(self):
            calls.append(self.path)
            self.rfile.read(int(self.headers["Content-Length"]))
            self.send_response(429)
            self.send_header("Retry-After", "3600")
            self.send_header("Content-Length", "0")
            self.end_headers()

        def log_message(self, *args):
            pass

    server = HTTPServer(("127.0.0.1", 0), LimitReached)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    monkeypatch.setenv("GEMINI_API_KEY", "test")
    monkeypatch.setenv("GOOGLE_GEMINI_BASE_URL", f"http://127.0.0.1:{server.server_port}")
    result = []

    def run():
        try:
            ask("Question", df)
        except AssistantError as error:
            result.append(error)

    thread = threading.Thread(target=run, daemon=True)
    thread.start()
    thread.join(timeout=15)
    server.shutdown()
    assert len(calls) == 1
    assert result and isinstance(result[0], RateLimited)


def test_daily_limit_stops_and_resets():
    limit = DailyLimit(2)
    limit.use_one(date(2027, 1, 1))
    limit.use_one(date(2027, 1, 1))
    with pytest.raises(AssistantError):
        limit.use_one(date(2027, 1, 1))
    limit.use_one(date(2027, 1, 2))
