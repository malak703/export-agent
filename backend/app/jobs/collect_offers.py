"""Collect offers sequentially with durable monthly cache entries."""
from fastapi import HTTPException
from sqlalchemy import select
from app.api.research import TIERS, collect_offers
from app.db.models import Country
from app.db.session import SessionLocal


def main():
    with SessionLocal() as db:
        markets = list(db.scalars(select(Country.code).where(Country.active).order_by(Country.code)))
    total = 0
    for brand in ["Hankook", *(b for b in TIERS if b != "Hankook")]:
        for market in markets:
            with SessionLocal() as db:
                try:
                    result = collect_offers(market, brand, db)
                except HTTPException as error:
                    status = getattr(error.__cause__, "code", None)
                    print(market, brand, "provider error", status or error.status_code, flush=True)
                    if status in (401,402,403,429,432,433) or error.status_code == 503:
                        return
                    continue
                total += result["count"]
                print(market, brand, result["count"], "matching offers; cumulative", total, flush=True)


if __name__ == "__main__":
    main()
