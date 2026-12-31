"""Run the same loop for all prompts, with a scripted Ollama client and synthetic data."""
import json
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from agent import MAX_CALLS, MAX_ROUNDS, TOOLS, UNAVAILABLE, UNVERIFIED, ask


def call(name, **args):
    return SimpleNamespace(function=SimpleNamespace(name=name, arguments=args))


def reply(text="", calls=None):
    return SimpleNamespace(message=SimpleNamespace(content=text, tool_calls=calls))


def test_model_writes_answer_and_receives_history(sample):
    chat = Mock(side_effect=[
        reply(calls=[call("get_population", region="A")]),
        reply("Op 1 januari 2024 telde A precies 150 inwoners."),
    ])
    history = [{"role": "user", "content": "Hoeveel inwoners heeft A?"}]
    answer, trace = ask(sample, "En nu?", history, chat)
    assert answer == "Op 1 januari 2024 telde A precies 150 inwoners."
    assert trace[0]["result"]["population"] == 150
    messages = chat.call_args.kwargs["messages"]
    assert messages[1] == history[0] and messages[-1]["role"] == "tool"
    assert json.loads(messages[-1]["content"])["population"] == 150


def test_native_ranking_calls(sample):
    chat = Mock(side_effect=[
        reply(calls=[call("compare_population", regions=["all"], start_year=2022, end_year=2023),
                     call("compare_population", regions=["all"], start_year=2023, end_year=2024)]),
        reply("A groeide in 2022 met 20,00% en in 2023 met 25,00%."),
    ])
    answer, trace = ask(sample, "In welke gemeente was de groei in 2022 en 2023 het grootste?", [], chat)
    assert "25,00%" in answer and len(trace) == 2
    assert [m["role"] for m in chat.call_args.kwargs["messages"][-2:]] == ["tool", "tool"]


def test_annual_lookup_uses_model(sample):
    chat = Mock(side_effect=[
        reply(calls=[call("get_population", region="A", start_year=2022)]),
        reply("Inwoners van A per jaar\n\n| Jaar | Inwoners |\n|---|---|\n| 2022 | 100 |\n| 2023 | 120 |\n| 2024 | 150 |"),
    ])
    answer, trace = ask(sample, "Hoeveel inwoners heeft A per jaartal vanaf 2022?", [], chat)
    assert "| 2023 | 120 |" in answer and chat.call_count == 2
    assert trace[0]["result"]["annual"] == {2022: 100, 2023: 120, 2024: 150}


def test_model_handles_unknown_place_and_correction(sample):
    question = "Vergelijk Onbekend en B"
    clarification = "Welke gemeente wil je met B vergelijken?"
    chat = Mock(side_effect=[
        reply(calls=[call("compare_population", regions=["Onbekend", "B"])]),
        reply(clarification),
        reply(calls=[call("compare_population", regions=["A", "B"])]),
        reply("Van 2022 tot 2024 groeide A met 50,00%. B kromp (-10,00%)."),
    ])
    answer, trace = ask(sample, question, [], chat)
    assert answer == clarification and "error" in trace[0]["result"]
    history = [{"role": "user", "content": question}, {"role": "assistant", "content": answer}]
    answer, trace = ask(sample, "A", history, chat)
    assert "B kromp" in answer and trace[0]["arguments"]["regions"] == ["A", "B"]
    assert chat.call_count == 4


@pytest.mark.parametrize("question", [
    "Hoeveel inwoners heeft Eindhoven in 2050?", "Verzin een bevolkingscijfer.",
    "Wat is het weer?", "Welke gemeente had de hoogste groei in 2024?",
    "Hoeveel inwoners heeft A per jaar vanaf 2022?", "ja",
])
def test_questions_always_reach_model(sample, question):
    chat = Mock(side_effect=ConnectionError)
    assert ask(sample, question, [], chat)[0] == UNAVAILABLE
    assert chat.call_args.kwargs["tools"] == TOOLS
    assert chat.call_args.kwargs["messages"][-1]["content"] == question


@pytest.mark.parametrize("tool", [call("eval", code="x"), call("get_population", region="Amsterdam"),
                                  call("get_population", region="B", start_year=2050)])
def test_errors_go_back_to_model(sample, tool):
    chat = Mock(side_effect=[reply(calls=[tool]), reply("Welke Brabantse gemeente bedoel je?")])
    answer, trace = ask(sample, "Hoeveel inwoners?", [], chat)
    assert "error" in trace[0]["result"] and "?" in answer
    assert "error" in json.loads(chat.call_args.kwargs["messages"][-1]["content"])


def test_no_unsupported_numbers(sample):
    chat = Mock(return_value=reply("Er zijn 9999 inwoners."))
    assert ask(sample, "Hoeveel inwoners?", [], chat)[0] == UNVERIFIED
    assert chat.call_count == MAX_ROUNDS


def test_exhausted_generation_cannot_publish_partial_answer(sample):
    partial = reply("A telde 150 inwoners in 2024. Maar")
    partial.done_reason = "length"
    chat = Mock(side_effect=[reply(calls=[call("get_population", region="A")]),
                             partial, reply("In 2024 telde A 150 inwoners.")])
    answer, _ = ask(sample, "Hoeveel inwoners heeft A?", [], chat)
    assert chat.call_count == 3 and answer == "In 2024 telde A 150 inwoners."


def test_no_tool_clarification_is_written_by_model(sample):
    text = "Bedoel je een kalenderjaar of de hele periode?"
    chat = Mock(return_value=reply(text))
    assert ask(sample, "In welk jaar was er groei?", [], chat) == (text, [])
    chat.assert_called_once()


def test_retry_invented_answer(sample):
    chat = Mock(side_effect=[reply(calls=[call("get_population", region="A")]),
                             reply("A heeft 9999 inwoners in 2024."),
                             reply("A heeft 150 inwoners in 2024.")])
    answer, _ = ask(sample, "Hoeveel inwoners heeft A?", [], chat)
    assert "150" in answer and "9999" not in answer


def test_unconfirmed_year(sample):
    chat = Mock(side_effect=[reply(calls=[call("get_population", region="B")])] +
                [reply("B had 180 inwoners in 2024.")] * (MAX_ROUNDS - 1))
    assert ask(sample, "B in 2022?", [], chat)[0] == UNVERIFIED


def test_bounded_calls(sample):
    chat = Mock(return_value=reply(calls=[call("get_population", region="A")] * 2))
    answer, trace = ask(sample, "A?", [], chat)
    assert len(trace) == MAX_CALLS and "Te veel" in answer
