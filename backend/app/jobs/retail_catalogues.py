"""Direct retail catalogues. Run with python -m app.jobs.retail_catalogues."""
import json
import logging
import re
from datetime import datetime, timezone
from decimal import Decimal
from html import unescape
from urllib.parse import urlencode, urlsplit
from urllib.request import Request, urlopen

from sqlalchemy import select, text

from app.api.research import TIERS
from app.db.models import Brand, Country, PriceObservation, Product, Setting
from app.db.session import SessionLocal
from app.tools.verified_offers import extract, variant


SHOPS = {"KE": "www.tyrechapchap.co.ke", "MA": "emptmaroc.com"}


def products(domain, brand):
    for page in range(1, 101):
        query = urlencode(dict(search=brand, per_page=50, page=page, orderby="id", order="asc"))
        url = f"https://{domain}/wp-json/wc/store/v1/products?{query}"
        with urlopen(Request(url, headers={"Accept":"application/json","User-Agent":"TyreMarketStudy/1.0"}), timeout=35) as response:
            records = json.load(response)
            last = int(response.headers.get("X-WP-TotalPages", 0))
        if not isinstance(records,list):
            raise ValueError("Expected a retail product list")
        yield from records
        if len(records)<50 or (last and page>=last):
            return
    raise RuntimeError("Catalogue exceeded the pagination limit")


def shop_line(item, currency, domain):
    price = item.get("prices") or {}
    link = item.get("permalink") or ""
    if (item.get("type") != "simple" or item.get("is_in_stock") is not True or
            price.get("currency_code") != currency or price.get("price_range") or
            urlsplit(link).hostname != domain or urlsplit(link).scheme != "https"):
        return None
    name = unescape(item.get("name") or "").strip()
    amount = str(price.get("price") or "")
    digits = price.get("currency_minor_unit")
    if not amount.isdigit() or not isinstance(digits,int) or not 0 <= digits <= 4:
        return None
    name = re.sub(r"(?<=\d)-(?=\d{3}/)", " ", name)
    return name, link, f"{name} {currency} {Decimal(amount).scaleb(-digits):f}"


def collect(code, brand):
    today = datetime.now(timezone.utc).date()
    domain = SHOPS[code]
    key = f"retail-found:{today:%Y-%m}:{code}:{brand}"
    with SessionLocal.begin() as db:
        if db.get_bind().dialect.name == "postgresql":
            db.execute(text("select pg_advisory_xact_lock(hashtext(:key))"), {"key":key})
        if db.get(Setting,key):
            return 0
        market = db.scalar(select(Country).where(Country.code==code,Country.active))
        company = db.scalar(select(Brand).where(Brand.name==brand))
        if not market or not company:
            return 0
        specs = {(p.size,p.load_index,p.speed_rating,*[flag.endswith("=1") for flag in variant(p.description).split(";")])
                 for p in db.scalars(select(Product)) if p.size and p.load_index and p.speed_rating}
        if not specs:
            return 0
        count = 0
        found = []
        for item in products(domain,brand):
            row = shop_line(item,market.currency,domain)
            if not row:
                continue
            name,link,line = row
            matches = extract(line,link,code,market.currency,brand,TIERS,specs,market.name,market.name)
            found.append([market.name,brand,name,float(line.rsplit(" ",1)[1]),market.currency,link,
                          "Matched" if matches else "No exact match",today.isoformat()])
            for spec,amount,quote in matches:
                fields = dict(country_id=market.id,brand_id=company.id,size=spec[0],load_index=spec[1],
                              speed_rating=spec[2],category=variant(quote),price=amount,currency=market.currency,
                              price_type="advertised",source_url=link,collected_on=today)
                if not db.scalar(select(PriceObservation.id).filter_by(**fields)):
                    db.add(PriceObservation(**fields,product_line=name[:160],source_type="retail_catalogue",
                                            availability=True,confidence="high"))
                    db.flush()
                    count += 1
        db.add(Setting(key=key,value={"new_offers":count,"found":found}))
        return count


def main():
    failures = []
    for code in SHOPS:
        for brand in TIERS:
            try:
                print(code,brand,collect(code,brand),flush=True)
            except Exception as exc:
                failures.append((code,brand))
                logging.error("%s %s: %s",code,brand,exc)
    if failures:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
