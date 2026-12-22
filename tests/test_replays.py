"""Replay real LLM answers through the judge, offline. See tests/data/llm_replays.yaml."""

import json
from pathlib import Path

import pytest
import yaml
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage
from langchain_core.outputs import ChatGeneration, ChatResult

from fairclear import LangChainJudge, Source, check
from fairclear.judge import find_quote

CASES = yaml.safe_load(
    (Path(__file__).parent / "data" / "llm_replays.yaml").read_text(encoding="utf-8")
)
JUDGEMENT_IDS = {"fair-clear-not-misleading", "consumer-understanding"}


class ReplayModel(BaseChatModel):
    """Returns a recorded answer, as a tool call or as JSON text."""

    answer: dict
    as_tool_call: bool = True

    @property
    def _llm_type(self) -> str:
        return "replay"

    def bind_tools(self, tools, **kwargs):
        return self

    def _generate(self, messages, stop=None, run_manager=None, **kwargs):
        if self.as_tool_call:
            call = {"name": "Verdict", "args": self.answer, "id": "replay"}
            message = AIMessage("", tool_calls=[call])
        else:
            message = AIMessage(json.dumps(self.answer))
        return ChatResult(generations=[ChatGeneration(message=message)])


def run(case, as_tool_call):
    model = ReplayModel(answer=case["answer"], as_tool_call=as_tool_call)
    return check(case["promotion"], case["regime"], judge=LangChainJudge(model))


def test_the_replays_cover_clean_and_problem_promotions():
    assert len(CASES) == 12
    assert len({case["id"] for case in CASES}) == len(CASES)
    clean = [case for case in CASES if not case["answer"]["concerns"]]
    assert len(clean) >= 3
    assert {case["regime"] for case in CASES} == {"credit", "investment", "crypto"}


@pytest.mark.parametrize("as_tool_call", [True, False], ids=["tool-call", "json-text"])
@pytest.mark.parametrize("case", CASES, ids=[case["id"] for case in CASES])
def test_every_real_quote_is_kept(case, as_tool_call):
    report = run(case, as_tool_call)
    concerns = case["answer"]["concerns"]
    found = [(f.rule_id, f.evidence) for f in report.findings if f.source == Source.LLM]
    expected = [(c["rule_id"], find_quote(c["quote"], case["promotion"])) for c in concerns]

    assert report.rejected == []
    assert None not in [evidence for _, evidence in expected]
    assert found == expected
    assert set(report.judged) == JUDGEMENT_IDS


@pytest.mark.parametrize("case", CASES, ids=[case["id"] for case in CASES])
def test_both_ways_of_answering_give_the_same_report(case):
    assert run(case, True) == run(case, False)


@pytest.mark.parametrize("case", CASES, ids=[case["id"] for case in CASES])
def test_explanations_and_rewrites_are_carried_through(case):
    report = run(case, True)
    llm = [f for f in report.findings if f.source == Source.LLM]
    for finding, concern in zip(llm, case["answer"]["concerns"], strict=True):
        assert finding.explanation == concern["explanation"]
        assert finding.suggested_rewrite == concern.get("suggested_rewrite")
