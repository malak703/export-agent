from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import Job


def enqueue(db: Session, job_type: str, payload: dict) -> Job:
    job = Job(job_type=job_type, payload=payload, status="queued")
    db.add(job)
    db.commit()
    db.refresh(job)
    return job


def claim_next(db: Session, *, max_attempts: int = 3) -> Job | None:
    job = db.scalar(select(Job).where(Job.status == "queued", Job.attempts < max_attempts)
                    .order_by(Job.created_at, Job.id).with_for_update(skip_locked=True).limit(1))
    if job is None:
        return None
    job.status = "running"
    job.attempts += 1
    db.commit()
    db.refresh(job)
    return job


def finish(db: Session, job_id: int, *, result: dict | None = None,
           error: str | None = None, needs_approval: bool = False, max_attempts: int = 3) -> None:
    job = db.get(Job, job_id)
    if job is None:
        raise ValueError(f"Job {job_id} does not exist")
    job.status = ("pending_approval" if needs_approval else
                  ("queued" if error and job.attempts < max_attempts else
                   ("failed" if error else "completed")))
    job.result = result
    job.error = error
    db.commit()
