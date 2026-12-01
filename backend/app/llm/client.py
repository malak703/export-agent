"""Small Anthropic client wrapper. Import the SDK only when configured and used."""

from typing import Any
import json

from pydantic import BaseModel, ValidationError

from datetime import datetime, timezone
from sqlalchemy import func, select, text

from app.config import settings
from app.llm.cache import cache_key, delete_cached, get_cached, set_cached
from app.db.models import Setting, TokenUsage
from app.db.session import SessionLocal
from app.llm.router import model_for_task
from app.llm.token_ledger import ledger

def _reserve(month: str, amount: int) -> None:
    """Reserve a conservative maximum before dispatch, shared across workers."""
    with SessionLocal.begin() as db:
        if db.get_bind().dialect.name == "postgresql":
            db.execute(text("SELECT pg_advisory_xact_lock(39481023)"))
        key = f"token-budget:{month}"
        counter = db.get(Setting, key)
        used = counter.value["tokens"] if counter else int(db.scalar(
            select(func.coalesce(func.sum(TokenUsage.input_tokens + TokenUsage.output_tokens), 0))
            .where(TokenUsage.created_at >= datetime.fromisoformat(month + "-01"))) or 0)
        budget = min(settings.token_budget, 10_000_000)
        if amount > 0 and used + amount > budget:
            raise RuntimeError("Monthly token budget exhausted")
        value = {"tokens": max(0, used + amount)}
        if counter:
            counter.value = value
        else:
            db.add(Setting(key=key, value=value))
        ledger.used = value["tokens"]


def generate_text(*, task: str, agent: str, prompt_version: str, payload: Any,
                  system: str, max_tokens: int = 1000, essential: bool = False) -> str:
    model = model_for_task(task)
    key = cache_key(task=task, model=model, prompt_version=prompt_version,
                    payload={"system": system, "input": payload})
    cached = get_cached(key)
    if cached is not None:
        return cached
    if not settings.anthropic_api_key:
        raise RuntimeError("ANTHROPIC_API_KEY is required for this AI feature")
    from anthropic import Anthropic

    client = Anthropic(api_key=settings.anthropic_api_key, max_retries=0)
    messages = [{"role": "user", "content": json.dumps(payload, ensure_ascii=False, default=str)}]
    count = client.messages.count_tokens(model=model, system=system, messages=messages)
    month = datetime.now(timezone.utc).strftime("%Y-%m")
    reserved = count.input_tokens + max_tokens + 128
    _reserve(month, reserved)
    response = client.messages.create(
        model=model,
        max_tokens=max_tokens,
        system=system,
        messages=messages,
    )
    text = "".join(block.text for block in response.content if getattr(block, "type", None) == "text")
    usage = response.usage
    _reserve(month, usage.input_tokens + usage.output_tokens - reserved)
    with SessionLocal.begin() as db:
        db.add(TokenUsage(agent=agent, model=model, input_tokens=usage.input_tokens,
                          output_tokens=usage.output_tokens, purpose=task))
    set_cached(key, text)
    return text


def generate_json(*, task: str, agent: str, prompt_version: str, payload: Any,
                  system: str, response_model: type[BaseModel], max_tokens: int = 1000,
                  retries: int = 2) -> BaseModel:
    """Generate JSON and return only after validating it against a Pydantic schema."""
    schema = response_model.model_json_schema()
    feedback = ""
    for attempt in range(retries + 1):
        request_payload = {"input": payload, "output_schema": schema, "validation_feedback": feedback}
        version = f"{prompt_version}:json-v1"
        request_system = (system + "\nReturn only JSON matching this schema: "
                          + json.dumps(schema, ensure_ascii=False))
        key = cache_key(task=task, model=model_for_task(task), prompt_version=version,
                        payload={"system": request_system, "input": request_payload})
        text = generate_text(task=task, agent=agent, prompt_version=version,
                             payload=request_payload,
                             system=request_system,
                             max_tokens=max_tokens)
        try:
            return response_model.model_validate_json(text)
        except (ValidationError, ValueError, json.JSONDecodeError) as exc:
            delete_cached(key)
            feedback = f"The prior response failed validation: {exc}. Return corrected JSON only."
    raise ValueError(f"Model response failed {response_model.__name__} validation after {retries + 1} attempts")
