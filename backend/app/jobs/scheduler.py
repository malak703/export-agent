"""Process one durable market/brand checkpoint per transaction."""
import logging
import time

from fastapi import HTTPException
from sqlalchemy import select
from app.api.research import collect_offers, run_pipeline
from app.db.models import Job
from app.db.session import SessionLocal


def advance():
    # Separate sessions keep the job lock through the collector's cache commits.
    with SessionLocal.begin() as control:
        job = control.scalar(select(Job).where(Job.job_type=="market_study",
            Job.status.in_(["queued","running"])).order_by(Job.id).with_for_update(skip_locked=True).limit(1))
        if job is None:
            return False
        progress = dict(job.result)
        pairs = job.payload["pairs"]
        if progress["checked"] >= len(pairs):
            job.status = "partial" if progress["failures"] else "completed"
            return True
        code,brand,*target = pairs[progress["checked"]]
        job.status = "running"
        from app.jobs.retail_catalogues import SHOPS, collect
        if not target and code in SHOPS:
            try:
                progress["offers"] += collect(code,brand)
            except Exception:
                logging.exception("Retail catalogue unavailable for %s / %s",code,brand)
        try:
            with SessionLocal() as data:
                result = run_pipeline(code,brand,data,"collect",target[0]) if target else collect_offers(code,brand,data)
                progress["offers"] += result["count"]
        except HTTPException as exc:
            progress["failures"] = [*progress["failures"],f"{code} / {brand}"]
            if getattr(exc.__cause__,"code",None) in (401,402,403,429,432,433) or exc.status_code==503:
                job.status = "paused"
        progress["checked"] += 1
        job.result = progress
        return True


def main():
    while True:
        try:
            if advance():
                continue
        except Exception:
            logging.exception("Market worker checkpoint failed")
        time.sleep(20)


if __name__ == "__main__":
    main()
