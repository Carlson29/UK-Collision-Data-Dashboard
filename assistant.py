"""Connects a question in plain English to the counting functions in ask_data.py.

The loop:
1. Send the question to Gemini, with a description of three counting functions.
2. Gemini replies with the function it wants and the settings to use.
3. This code checks the settings, runs the function and sends the numbers back.
4. Gemini either asks for another count or writes the answer.

Gemini never sees the data file and never runs code. It only sees the numbers
these functions return.
"""

import json
import os
import threading
from dataclasses import dataclass, field
from datetime import datetime, timezone

from google import genai

# The library has no public name for these errors yet, so its version is pinned in requirements.txt.
from google.genai import _interactions_errors as errors

from ask_data import ALLOWED_COLUMNS, compare_groups, count_collisions, severe_share

MODEL = os.environ.get("ASK_DATA_MODEL", "gemini-helium")
THINKING = os.environ.get("ASK_DATA_THINKING", "medium")
MAX_ROUNDS = 5  # stop a question that keeps asking for more counts
MAX_TOKENS = 8000  # per reply, so one question cannot use up the allowance
MAX_QUESTION_LENGTH = 300

FUNCTIONS = {
    "count_collisions": count_collisions,
    "compare_groups": compare_groups,
    "severe_share": severe_share,
}


class AssistantError(Exception):
    """A problem with a message that is safe to show to the person asking."""


class ServiceUnavailable(AssistantError):
    """Gemini could not be reached or used, so the question was never answered."""


class Busy(ServiceUnavailable):
    """A problem that may go away in a minute."""


class RateLimited(Busy):
    """The allowance for this minute or this day is used up."""


@dataclass
class Answer:
    text: str
    calls: list = field(default_factory=list)  # each: {"function", "settings", "result"}
    input_tokens: int = 0
    output_tokens: int = 0


# --- What Gemini is told ---------------------------------------------------


def build_tools():
    """Describe the three functions and the settings each one needs."""
    filters = {
        "type": "array",
        "description": "Only count collisions matching all of these. Use an empty list for every collision.",
        "items": {
            "type": "object",
            "properties": {
                "column": {"type": "string", "enum": ALLOWED_COLUMNS},
                "value": {"type": "string", "description": "A value from the list for that column, copied exactly."},
            },
            "required": ["column", "value"],
        },
    }
    group_by = {"type": "string", "enum": ALLOWED_COLUMNS, "description": "The column to compare."}

    def tool(name, description, properties):
        return {
            "type": "function",
            "name": name,
            "description": description,
            "parameters": {"type": "object", "properties": properties, "required": list(properties)},
        }

    return [
        tool("count_collisions", "Count the collisions that match the filters. Returns one number.", {"filters": filters}),
        tool(
            "compare_groups",
            "Count collisions in every group of a column, biggest first. Use for 'which has the most' and for trends by month or hour.",
            {"group_by": group_by, "filters": filters},
        ),
        tool(
            "severe_share",
            "For every group of a column, the percentage of collisions that were Fatal or Serious, biggest first. Use for 'most dangerous' or 'most severe'.",
            {"group_by": group_by, "filters": filters},
        ),
    ]


def build_system_prompt(df):
    """The rules, plus every value that can be used in a filter."""
    values = "\n".join(f"- {c}: {', '.join(str(v) for v in sorted(df[c].unique()))}" for c in ALLOWED_COLUMNS)
    return f"""You answer questions about one dataset: {len(df):,} road collisions reported to police in Great Britain from 1 January to 30 June 2025.

Get every number from the tools. Do not use figures from memory. You may add or compare numbers the tools returned.

The data cannot answer everything. It has no other months or years, no causes, no driver details, no place names in these tools, and nothing about how much traffic there was. If a question needs any of that, say so plainly and do not guess. If you can answer a close alternative, offer it in one sentence.

Counts are not risk. Friday having more collisions does not show that driving on a Friday is more dangerous. When someone asks what is most dangerous or most severe, use severe_share and say that it is the share of collisions that were fatal or serious.

A speed_limit of -1 means it was not recorded.

Answer in one to three short sentences of plain text, without markdown. Include the key number and write thousands with a comma. If the message is not a question about this dataset, say what you can help with.

Columns and values you can filter by:
{values}"""


# --- Running what Gemini asks for ------------------------------------------


def convert_filters(df, filters):
    """Turn [{"column": "hour", "value": "17"}] into {"hour": 17}."""
    result = {}
    for item in filters:
        column, value = item["column"], item["value"]
        if column in result:
            raise ValueError(f"{column} is used twice. Use compare_groups to compare values of one column.")
        if column in df.columns and df[column].dtype.kind == "i":
            try:
                value = int(value)
            except ValueError:
                raise ValueError(f"{column} needs a whole number, not {value}") from None
        result[column] = value
    return result


def run_function(df, name, settings):
    """Run one counting function with the settings Gemini chose."""
    if name not in FUNCTIONS:
        raise ValueError(f"Unknown function: {name}")
    settings = dict(settings)
    settings["filters"] = convert_filters(df, settings.get("filters", []))
    return settings, FUNCTIONS[name](df, **settings)


def check_question(question):
    """Reject an empty or very long question before it costs anything. Returns it tidied."""
    question = question.strip()
    if not question:
        raise AssistantError("Please type a question.")
    if len(question) > MAX_QUESTION_LENGTH:
        raise AssistantError(f"Please keep the question to {MAX_QUESTION_LENGTH} characters or fewer.")
    return question


def ask(question, df, client=None):
    """Answer one question. Raises AssistantError if it cannot."""
    question = check_question(question)
    client = client or connect()
    # The whole conversation is sent each time, because Google is asked not to store it.
    history = [{"type": "user_input", "content": [{"type": "text", "text": question}]}]
    answer = Answer(text="")
    system = build_system_prompt(df)
    tools = build_tools()

    for _ in range(MAX_ROUNDS):
        reply = send(client, system, tools, history)
        if reply.usage:
            answer.input_tokens += reply.usage.total_input_tokens or 0
            answer.output_tokens += (reply.usage.total_output_tokens or 0) + (reply.usage.total_thought_tokens or 0)

        # Any other status (cut off, failed, cancelled) can hold an incomplete request.
        if reply.status not in ("completed", "requires_action"):
            raise AssistantError("The assistant could not answer that. Please try asking in another way.")

        steps = reply.steps or []
        requests = [step for step in steps if step.type == "function_call"]
        if not requests:
            answer.text = (reply.output_text or "").strip()
            if not answer.text:
                raise AssistantError("The assistant did not give an answer. Please try again.")
            return answer

        # The reply goes back unchanged, followed by the results of everything it asked for.
        history.extend(step.model_dump() for step in steps)
        for request in requests:
            result = {"type": "function_result", "name": request.name, "call_id": request.id}
            try:
                settings, output = run_function(df, request.name, request.arguments)
                answer.calls.append({"function": request.name, "settings": settings, "result": output})
                text = json.dumps(output)
            except (ValueError, KeyError, TypeError) as error:
                # Gemini sees the message and can correct itself.
                text = f"Error: {error}"
                result["is_error"] = True
            history.append({**result, "result": [{"type": "text", "text": text}]})

    raise AssistantError("That question needed too many steps. Please try a simpler one.")


def has_key():
    return bool(os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY"))


def connect():
    if not has_key():
        raise ServiceUnavailable("The assistant is not set up yet.")
    # Without this, the library waits as long as Google asks before trying again. After the
    # daily limit that is hours, with nothing on the screen. One attempt fails straight away.
    return genai.Client(http_options={"retry_options": {"attempts": 1}})


def send(client, system, tools, history):
    """One request to Gemini, with errors turned into messages people can understand."""
    try:
        return client.interactions.create(
            model=MODEL,
            store=False,
            system_instruction=system,
            tools=tools,
            input=history,
            generation_config={
                "max_output_tokens": MAX_TOKENS,
                "thinking_level": THINKING,
                # Answer or call a function, but only with settings in the right format.
                "tool_choice": "validated",
            },
            timeout=60.0,
        )
    except errors.RateLimitError as error:
        # Says which limit was reached.
        print(f"Gemini limit: {error}")
        raise RateLimited("The assistant has reached its limit for now. Please try again later.") from None
    except errors.APIConnectionError:
        raise Busy("Could not reach the assistant. Please try again.") from None
    except errors.APIError as error:
        # For the person running the app. The key is never part of this message.
        print(f"Gemini error: {error}")
        kind = Busy if (error.status_code or 0) >= 500 else ServiceUnavailable
        raise kind("The assistant is not available right now.") from None


# --- Protecting the budget -------------------------------------------------


class DailyLimit:
    """Allows a set number of questions a day, shared by everyone using the dashboard.

    The count is kept in memory, so it starts again if the app restarts. Google's own
    limits are the real protection.
    """

    def __init__(self, limit):
        self.limit = limit
        self.day = None
        self.used = 0
        self.lock = threading.Lock()

    def use_one(self, today=None):
        today = today or datetime.now(timezone.utc).date()
        with self.lock:
            if today != self.day:
                self.day, self.used = today, 0
            if self.used >= self.limit:
                raise AssistantError("The daily limit for questions has been reached. Please come back tomorrow.")
            self.used += 1
