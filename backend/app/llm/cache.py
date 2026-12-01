import hashlib
import json
from threading import Lock
from typing import Any

from app.db.models import LLMCache
from app.db.session import SessionLocal

_cache: dict[str, str] = {}
_lock = Lock()


def cache_key(*, task: str, model: str, prompt_version: str, payload: Any) -> str:
    encoded = json.dumps(payload, sort_keys=True, ensure_ascii=False, separators=(",", ":"), default=str)
    material = "\0".join((task, model, prompt_version, encoded)).encode("utf-8")
    return hashlib.sha256(material).hexdigest()


def get_cached(key: str) -> str | None:
    with _lock:
        value = _cache.get(key)
    if value is not None:
        return value
    with SessionLocal() as db:
        row = db.get(LLMCache, key)
        value = row.value if row else None
    if value is not None:
        with _lock:
            _cache[key] = value
    return value


def set_cached(key: str, value: str) -> None:
    with _lock:
        _cache[key] = value
    with SessionLocal() as db:
        row = db.get(LLMCache, key)
        if row is None:
            db.add(LLMCache(cache_key=key, value=value))
        else:
            row.value = value
        db.commit()


def delete_cached(key: str) -> None:
    with _lock:
        _cache.pop(key, None)
    with SessionLocal() as db:
        row = db.get(LLMCache, key)
        if row is not None:
            db.delete(row)
            db.commit()
