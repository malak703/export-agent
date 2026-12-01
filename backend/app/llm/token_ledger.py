from dataclasses import dataclass, field
from threading import Lock


@dataclass
class TokenLedger:
    budget: int
    used: int = 0
    calls: list[dict] = field(default_factory=list)
    _lock: Lock = field(default_factory=Lock, repr=False)

    @property
    def percentage(self) -> float:
        return (self.used / self.budget * 100) if self.budget else 100.0

    def record(self, *, agent: str, model: str, input_tokens: int, output_tokens: int,
               purpose: str, essential: bool = False) -> dict:
        tokens = max(0, input_tokens) + max(0, output_tokens)
        with self._lock:
            if self.budget <= 0 or (self.percentage >= 98 and not essential):
                raise RuntimeError("Non-essential model calls are paused at the token budget limit")
            entry = {"agent": agent, "model": model, "input_tokens": input_tokens,
                     "output_tokens": output_tokens, "tokens": tokens, "purpose": purpose}
            self.calls.append(entry)
            self.used += tokens
            entry["budget_percent"] = self.percentage
            entry["warning"] = self.percentage >= 70
            entry["downgrade_recommended"] = self.percentage >= 90
            return entry


from app.config import settings

ledger = TokenLedger(settings.token_budget)
