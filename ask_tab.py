"""The "Ask the data" tab: a question box, the answer, and how it was worked out."""

import asyncio
import os

import pandas as pd
from shiny import module, reactive, render, ui

import assistant
from assistant import AssistantError, DailyLimit

# Shared by everyone using the dashboard, not one limit each.
daily_limit = DailyLimit(int(os.environ.get("ASK_DATA_DAILY_LIMIT", "50")))

EXAMPLES = [
    "Which day has the most fatal collisions?",
    "Which speed limit has the highest share of serious collisions?",
    "How many collisions happened in fog?",
]

FUNCTION_LABELS = {
    "count_collisions": "Counted collisions",
    "compare_groups": "Counted collisions for each",
    "severe_share": "Percentage fatal or serious for each",
}


def readable(column):
    return column.replace("_", " ")


def describe_call(call):
    """One line saying what was counted, e.g. 'Counted collisions for each day of week, where ...'."""
    settings = call["settings"]
    text = FUNCTION_LABELS[call["function"]]
    if "group_by" in settings:
        text += f" {readable(settings['group_by'])}"
    if settings["filters"]:
        text += ", where " + " and ".join(f"{readable(c)} is {v}" for c, v in settings["filters"].items())
    return text


def result_table(call):
    """The numbers a function returned, as a small table."""
    result = call["result"]
    if not isinstance(result, dict):
        return ui.p(ui.strong(f"{result:,}"))
    is_share = call["function"] == "severe_share"
    rows = [
        ui.tags.tr(ui.tags.td(str(name)), ui.tags.td(f"{value}%" if is_share else f"{value:,}", class_="text-end"))
        for name, value in result.items()
    ]
    return ui.tags.table(ui.tags.tbody(*rows), class_="table table-sm", style="max-width: 420px")


@module.ui
def ask_tab_ui():
    return ui.card(
        ui.card_header("Ask the data"),
        ui.p(
            "Type a question about road collisions reported in Great Britain from January to June 2025. "
            "An AI model picks what to count, and tested code does the counting."
        ),
        ui.input_text("question", "Your question", placeholder=EXAMPLES[0], width="100%"),
        ui.div(
            *[ui.input_action_button(f"example{i}", text, class_="btn-sm btn-outline-secondary me-2 mb-2") for i, text in enumerate(EXAMPLES)]
        ),
        ui.div(ui.input_task_button("ask", "Ask", label_busy="Working it out...")),
        ui.output_ui("answer"),
        ui.p(
            "AI can make mistakes, so check the numbers shown under the answer. "
            "Questions are sent to Google, which runs the AI model (Gemini). Please do not type personal details.",
            class_="text-muted small",
        ),
    )


@module.server
def ask_tab_server(input, output, session, data: pd.DataFrame):
    @ui.bind_task_button(button_id="ask")
    @reactive.extended_task
    async def answer_question(question):
        # Runs in the background, so the rest of the dashboard keeps working.
        try:
            assistant.check_question(question)
            daily_limit.use_one()
            return question, await asyncio.to_thread(assistant.ask, question, data), None
        except AssistantError as error:
            return question, None, str(error)

    @reactive.effect
    @reactive.event(input.ask)
    def start():
        answer_question(input.question())

    def add_example(i):
        @reactive.effect
        @reactive.event(input[f"example{i}"])
        def fill():
            ui.update_text("question", value=EXAMPLES[i])

    for i in range(len(EXAMPLES)):
        add_example(i)

    @render.ui
    def answer():
        if answer_question.status() == "initial":
            return None
        if answer_question.status() == "error":
            return ui.div("Something went wrong. Please try again.", class_="alert alert-warning")
        question, result, problem = answer_question.result()
        if problem:
            return ui.div(problem, class_="alert alert-warning")
        if result.calls:
            workings = [ui.div(ui.p(describe_call(c), class_="mb-1"), result_table(c)) for c in result.calls]
        else:
            workings = [ui.p("Nothing was counted for this answer.")]
        return ui.div(
            ui.p(question, class_="text-muted mb-1"),
            ui.p(result.text, class_="fs-5"),
            ui.tags.details(ui.tags.summary("How this was worked out"), *workings, open=True),
        )
