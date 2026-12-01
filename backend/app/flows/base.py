from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from typing import Any


@dataclass
class FlowState:
    values: dict[str, Any] = field(default_factory=dict)
    status: str = "ready"
    pending_approval_at: str | None = None


class Flow:
    """A minimal resumable flow primitive with explicit director approval gates."""

    def __init__(self, steps: Sequence[tuple[str, Callable[[FlowState], None]]],
                 approval_gates: set[str] | None = None):
        self.steps = list(steps)
        self.approval_gates = approval_gates or set()

    def run(self, state: FlowState, *, approved: bool = False) -> FlowState:
        if state.status == "pending_approval":
            if not approved:
                return state
            state.status = "running"
        start = 0
        if state.pending_approval_at:
            names = [name for name, _ in self.steps]
            start = names.index(state.pending_approval_at) + 1
            state.pending_approval_at = None
        for name, function in self.steps[start:]:
            function(state)
            if name in self.approval_gates:
                state.status = "pending_approval"
                state.pending_approval_at = name
                return state
        state.status = "completed"
        return state
