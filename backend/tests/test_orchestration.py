import pytest

from app.flows.base import Flow, FlowState
from app.llm.cache import cache_key
from app.llm.token_ledger import TokenLedger


def test_flow_waits_for_approval_then_resumes_once():
    state = FlowState()
    calls = []
    flow = Flow([
        ("validate", lambda s: calls.append("validate")),
        ("approve", lambda s: calls.append("approve")),
        ("apply", lambda s: calls.append("apply")),
    ], approval_gates={"approve"})
    assert flow.run(state).status == "pending_approval"
    assert calls == ["validate", "approve"]
    assert flow.run(state).status == "pending_approval"
    assert flow.run(state, approved=True).status == "completed"
    assert calls == ["validate", "approve", "apply"]


def test_cache_key_includes_task_and_prompt_version():
    common = {"model": "model-a", "payload": {"x": 1}}
    first = cache_key(task="mapping", prompt_version="v1", **common)
    assert first != cache_key(task="extraction", prompt_version="v1", **common)
    assert first != cache_key(task="mapping", prompt_version="v2", **common)


def test_token_ledger_warns_downgrades_and_stops_nonessential_calls():
    ledger = TokenLedger(budget=1000)
    assert ledger.record(agent="data", model="fast", input_tokens=700, output_tokens=0,
                         purpose="mapping")["warning"]
    record = ledger.record(agent="research", model="analysis", input_tokens=200, output_tokens=0,
                           purpose="interpretation")
    assert record["downgrade_recommended"]
    ledger.record(agent="research", model="fast", input_tokens=80, output_tokens=0,
                  purpose="extract")
    with pytest.raises(RuntimeError, match="paused"):
        ledger.record(agent="research", model="fast", input_tokens=1, output_tokens=0,
                      purpose="extract")
