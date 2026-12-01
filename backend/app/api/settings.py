from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.auth import current_user
from app.db.models import Brand, Country
from app.db.session import get_db
from app.db.models import Setting

router = APIRouter(prefix="/api/settings", tags=["settings"])


class CountryInput(BaseModel):
    active: bool = True
    code: str = Field(pattern=r"^[A-Za-z]{2}$")
    name: str = Field(min_length=1, max_length=120)
    currency: str | None = Field(default=None, pattern=r"^[A-Za-z]{3}$")
    config: dict = Field(default_factory=dict)


class BrandInput(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    is_our_brand: bool = False
    is_benchmark: bool = False


class MarketSettingsInput(BaseModel):
    countries: list[CountryInput] = Field(default_factory=list, max_length=20)
    brands: list[BrandInput] = Field(default_factory=list, max_length=9)


@router.get("/markets")
def get_market_settings(db: Session = Depends(get_db), _user: str = Depends(current_user)):
    countries = db.scalars(select(Country).order_by(Country.name)).all()
    brands = db.scalars(select(Brand).order_by(Brand.name)).all()
    return {
        "countries": [{"code": c.code, "name": c.name, "currency": c.currency,
                       "active": c.active, "config": c.config} for c in countries],
        "brands": [{"name": b.name, "is_our_brand": b.is_our_brand,
                    "is_benchmark": b.is_benchmark} for b in brands],
    }


@router.put("/markets")
def save_market_settings(body: MarketSettingsInput, db: Session = Depends(get_db),
                         _user: str = Depends(current_user)):
    codes = [item.code.upper() for item in body.countries]
    names = [item.name.strip().casefold() for item in body.brands]
    if len(codes) != len(set(codes)):
        raise HTTPException(status_code=422, detail="Country codes must be unique")
    if len(names) != len(set(names)):
        raise HTTPException(status_code=422, detail="Brand names must be unique")
    if sum(item.is_our_brand for item in body.brands) > 1:
        raise HTTPException(status_code=422, detail="Configure at most one company brand")
    if sum(item.is_benchmark for item in body.brands) > 1:
        raise HTTPException(status_code=422, detail="Configure at most one benchmark brand")

    for item in body.countries:
        code = item.code.upper()
        country = db.scalar(select(Country).where(Country.code == code))
        if country is None:
            country = Country(code=code, name=item.name.strip())
            db.add(country)
        country.name = item.name.strip()
        country.currency = item.currency.upper() if item.currency else None
        country.config = item.config
        country.active = item.active
    for item in body.brands:
        name = item.name.strip()
        brand = db.scalar(select(Brand).where(Brand.name == name))
        if brand is None:
            brand = Brand(name=name)
            db.add(brand)
        brand.is_our_brand = item.is_our_brand
        brand.is_benchmark = item.is_benchmark
    db.commit()
    return get_market_settings(db, _user)


class PricingRules(BaseModel):
    discount_pct: float = Field(default=9,ge=0,lt=100)
    cost_per_kg: float = Field(default=4.67,gt=0)
    target_usd: float = Field(default=80,gt=0)
    minimum_margin_pct: float = Field(default=0,ge=0,lt=100)


@router.get("/pricing")
def pricing_rules(db: Session=Depends(get_db),user: str=Depends(current_user)):
    row = db.get(Setting,"pricing:rules")
    return PricingRules(**(row.value if row else {})).model_dump()


@router.put("/pricing")
def save_pricing(body: PricingRules,db: Session=Depends(get_db),user: str=Depends(current_user)):
    db.merge(Setting(key="pricing:rules",value=body.model_dump()))
    db.commit()
    return body
