"""A judge reply stopped by the safety filter is never asked again (with or without the retry note)."""

from pydantic import BaseModel

from aiomim.facts import map_covering
from aiomim.llm import LLMRefusal


class _Item(BaseModel):
    n: int


class _Out(BaseModel):
    verdicts: list[_Item] = []


class _FakeLLM:
    def __init__(self, first):
        self.first, self.calls = first, []

    def map(self, stage, system, prompts, output):
        self.calls.append(list(prompts))
        if len(self.calls) == 1:
            return list(self.first)
        return [_Out(verdicts=[_Item(n=1), _Item(n=2)]) for _ in prompts]


def test_stopped_reply_is_not_retried():
    llm = _FakeLLM([LLMRefusal("the model's safety filter stopped this reply")])
    out = map_covering(llm, "sys", ["p"], _Out, [2], lambda r: r.verdicts)
    assert len(llm.calls) == 1
    assert out == [({}, 1, "the model's safety filter stopped this reply")]


def test_other_failures_and_incomplete_replies_are_still_retried_once():
    llm = _FakeLLM([ValueError("broken"), _Out(verdicts=[_Item(n=1)])])
    out = map_covering(llm, "sys", ["a", "b"], _Out, [2, 2], lambda r: r.verdicts)
    assert len(llm.calls) == 2 and len(llm.calls[1]) == 2
    assert all(attempts == 2 for _, attempts, _ in out)
