from collections.abc import Callable

from sqlalchemy.orm import Session

from app.db.models import Job
from app.jobs.queue import claim_next, finish

Handler = Callable[[dict], dict]


def run_one(db: Session, handlers: dict[str, Handler]) -> Job | None:
    job = claim_next(db)
    if job is None:
        return None
    try:
        handler = handlers.get(job.job_type)
        if handler is None:
            raise ValueError(f"No handler registered for job type: {job.job_type}")
        result = handler(job.payload)
        finish(db, job.id, result=result)
    except Exception as exc:
        finish(db, job.id, error=str(exc))
    db.refresh(job)
    return job
