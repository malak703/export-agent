from pathlib import PurePosixPath

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import settings
from app.auth import current_user
from app.db.models import Product
from app.db.session import get_db
from app.tools.excel_reader import read_products
from pydantic import BaseModel,Field

router = APIRouter(prefix="/api/data", tags=["data"])
ALLOWED_EXTENSIONS = {".xlsx", ".xlsm", ".csv"}


class ProductPriceInputs(BaseModel):
    hankook_price: float | None = Field(default=None,gt=0,allow_inf_nan=False)
    fob_price: float | None = Field(default=None,gt=0,allow_inf_nan=False)
    product_cost: float | None = Field(default=None,gt=0,allow_inf_nan=False)


@router.patch("/products/{product_id}/prices")
def edit_prices(product_id:int,body:ProductPriceInputs,db:Session=Depends(get_db),user:str=Depends(current_user)):
    product = db.get(Product,product_id)
    if product is None:
        raise HTTPException(404,"Product not found")
    for key,value in body.model_dump(exclude_unset=True).items():
        setattr(product,key,value)
    if "hankook_price" in body.model_fields_set:
        from app.db.models import Setting
        db.merge(Setting(key=f"benchmark-editor:{product_id}",value={"user":user,"amount":body.hankook_price}))
    db.commit()
    return {"code":product.code}


@router.post("/upload")
async def upload_products(file: UploadFile = File(...), preview: bool = False, skip_blocked: bool = False, db: Session = Depends(get_db),
                          _user: str = Depends(current_user)):
    filename = (file.filename or "").strip()
    if PurePosixPath(filename.replace("\\", "/")).suffix.lower() not in ALLOWED_EXTENSIONS:
        raise HTTPException(status_code=415, detail="Upload an Excel workbook or CSV")
    content = await file.read(settings.max_upload_mb * 1024 * 1024 + 1)
    if len(content) > settings.max_upload_mb * 1024 * 1024:
        raise HTTPException(status_code=413, detail=f"File exceeds {settings.max_upload_mb} MB limit")
    try:
        issues = []
        mapping, rows = read_products(content, max_rows=settings.max_upload_rows, csv_input=filename.lower().endswith(".csv"), issues=issues)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    if preview:
        return {"mapped_columns": list(mapping), "valid": len(rows), "issues": issues}
    if issues and not skip_blocked:
        raise HTTPException(status_code=422, detail=issues[0]["reason"])
    if not rows:
        raise HTTPException(status_code=422, detail="No product rows found in the workbook")

    imported = []
    for row in rows:
        code = row["code"]
        product = db.scalar(select(Product).where(Product.code == code))
        if product is None:
            product = Product(code=code)
            db.add(product)
        for field in ("description", "size", "load_index", "speed_rating", "weight_kg", "fob_price", "hankook_price",
                      "currency", "product_cost", "stock_quantity"):
            if field in row:
                setattr(product, field, row[field])
        product.source_upload = filename[:255]
        imported.append(product)
    db.commit()
    from app.api.research import enqueue_missing_hankook
    enqueue_missing_hankook(db)
    return {"filename": filename, "mapped_columns": mapping, "row_count": len(imported),
            "missing_fields": [field for field in ("size", "fob_price", "product_cost", "stock_quantity")
                               if field not in mapping],
            "products": [{"code": p.code, "description": p.description, "size": p.size,
                          "fob_price": p.fob_price, "currency": p.currency,
                          "product_cost": p.product_cost, "weight_kg": p.weight_kg,
                          "stock_quantity": p.stock_quantity} for p in imported]}


@router.get("/products")
def list_products(db: Session = Depends(get_db), _user: str = Depends(current_user)):
    products = db.scalars(select(Product).order_by(Product.code)).all()
    return [{"id": p.id, "code": p.code, "description": p.description, "size": p.size,
             "fob_price": p.fob_price, "currency": p.currency, "product_cost": p.product_cost,
             "weight_kg": p.weight_kg, "stock_quantity": p.stock_quantity} for p in products]


@router.get("/pricing")
def product_pricing(db: Session = Depends(get_db), _user: str = Depends(current_user), market: str | None = None):
    from collections import defaultdict
    from datetime import date, timedelta
    from statistics import median
    from app.db.models import Country, Brand, PriceObservation
    quotes = defaultdict(dict)
    fitted = defaultdict(dict)
    from app.api.settings import pricing_rules
    rules = pricing_rules(db,_user)
    destination = db.scalar(select(Country).where(Country.code==market)) if market else None
    cfg = (destination.config or {}) if destination else {}
    benchmark = db.scalar(select(Brand.name).where(Brand.is_benchmark.is_(True))) or "Hankook"
    if market:
        stmt = (select(PriceObservation).join(Country).join(Brand, Brand.id == PriceObservation.brand_id)
                .where(Country.code == market, Country.active, Brand.name == benchmark,
                       PriceObservation.excluded_reason.is_(None), PriceObservation.price > 0,
                       PriceObservation.collected_on >= date.today()-timedelta(days=90),
                       PriceObservation.collected_on <= date.today(),
                       PriceObservation.price_type.in_(["advertised","fitted"]))
                .order_by(PriceObservation.collected_on, PriceObservation.id))
        for obs in db.scalars(stmt):
            bucket = fitted if obs.price_type == "fitted" else quotes
            bucket[obs.size,obs.load_index,obs.speed_rating,obs.category,obs.currency][obs.source_url] = obs.price
    results = []
    for product in db.scalars(select(Product).order_by(Product.code)):
        currency = product.currency
        cost = product.product_cost
        if cost is None and currency == "USD" and product.weight_kg:
            cost = round(product.weight_kg * rules["cost_per_kg"], 2)
        from app.tools.verified_offers import variant
        key = (product.size,product.load_index,product.speed_rating,variant(product.description))
        matches = [(ccy, prices) for (*dimensions,ccy),prices in quotes.items() if tuple(dimensions)==key]
        fitting_fee = cfg.get("fitting_fee_per_tyre")
        if not matches and isinstance(fitting_fee,(int,float)) and fitting_fee>=0:
            for (*dims,ccy),prices in fitted.items():
                if tuple(dims)==key and destination and destination.currency==ccy:
                    net = {url:value-fitting_fee for url,value in prices.items() if value>fitting_fee}
                    if net:
                        matches.append((ccy,net))
        fitted_prices = [f"{median(values.values()):.2f} {ccy}" for (*dims,ccy),values in fitted.items() if tuple(dims)==key]
        reference = product.hankook_price
        source = product.source_upload
        if reference is not None:
            from app.db.models import Setting
            edit = db.get(Setting,f"benchmark-editor:{product.id}")
            if edit and edit.value.get("amount")==reference:
                source = "Entered by "+edit.value["user"]
        current = product.fob_price
        if reference is None and len(matches)==1:
            observed_currency,sources = matches[0]
            reference = median(sources.values())
            source = ", ".join(sorted(sources))
            if observed_currency != currency:
                current = cost = None
            currency = observed_currency
        price = round(reference * (1-rules["discount_pct"]/100), 2) if reference and product.size else None
        margin = round(price - cost, 2) if price is not None and cost is not None else None
        freight,capacity,duty,fees = (cfg.get(k) for k in ("freight_container","tyres_container","duty_pct","fees_per_tyre"))
        landed_base = price if price is not None else current
        landed = None
        if (landed_base is not None and currency==cfg.get("logistics_currency") and
                all(isinstance(x,(float,int)) and x>=0 for x in (freight,capacity,duty,fees)) and capacity>0):
            landed = round((landed_base + freight/capacity)*(1+duty/100)+fees,2)
        margin_pct = round(100*margin/price,2) if price and margin is not None else None
        results.append({"code": product.code, "size": product.size, "currency": currency,
                        "id":product.id,"input_currency":product.currency,"input_reference":product.hankook_price,
                        "input_cost":product.product_cost,"input_fob":product.fob_price,
                        "current_margin":round(current-cost,2) if current is not None and cost is not None else None,
                        "landed":landed,"landed_basis":"Proposed" if price is not None else "Current FOB",
                        "margin_pct":margin_pct,"price_per_kg":round(price/product.weight_kg,2) if price and product.weight_kg else None,
                        "target_gap":round(price-rules["target_usd"],2) if price and currency=="USD" else None,
                        "below_margin":margin_pct is not None and margin_pct<rules["minimum_margin_pct"],
                        "fitted_reference": ", ".join(fitted_prices) or None, "current_fob": current, "reference": reference, "price": price, "margin": margin,
                        "cost": cost, "source": source})
    return results
