from app.config import settings
from app.llm.token_ledger import ledger

TASK_MODELS = {
    "mapping": "fast", "classification": "fast", "extraction": "fast", "chat_simple": "fast",
    "interpretation": "analysis", "benchmark_summary": "analysis", "strategy": "strategy",
}


def model_for_task(task: str) -> str:
    tier = TASK_MODELS.get(task, "analysis")
    if ledger.percentage >= 90 and tier != "fast":
        tier = "fast"
    return {"fast": settings.model_fast, "analysis": settings.model_analysis,
            "strategy": settings.model_strategy}[tier]
