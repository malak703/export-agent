"""Monthly discovery cache. Search snippets are leads and never pricing evidence."""
from datetime import datetime, timezone
from http.client import HTTPException as HTTPProtocolError
from hashlib import sha256
import json
import logging

audit_log = logging.getLogger("uvicorn.error")
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select, text
from sqlalchemy.orm import Session
from pydantic import BaseModel

from app.auth import current_user
from app.config import settings
from app.db.models import Country, Product, Setting
from app.db.session import get_db

router = APIRouter(prefix="/api/research", dependencies=[Depends(current_user)])
TIERS = {"Bridgestone": 1, "Michelin": 1, "Goodyear": 1, "Hankook": 2,
         "Kumho": 2, "Nexen": 2, "Yokohama": 2}


class Scope(BaseModel):
    product: str
    country: str
    brand: str


@router.get("/options")
def options(db: Session = Depends(get_db)):
    return {"countries": [{"code": c.code, "name": c.name} for c in db.scalars(
        select(Country).where(Country.active).order_by(Country.name))], "tiers": TIERS}


@router.post("/find")
def find(scope: Scope, db: Session = Depends(get_db)):
    product = db.scalar(select(Product).where(Product.code == scope.product))
    country = db.scalar(select(Country).where(Country.code == scope.country, Country.active))
    if not product or not product.size or not country or scope.brand not in TIERS:
        raise HTTPException(422, "Select a parsed product, active market and competitor.")
    spec = " ".join(filter(None, [product.size, (product.load_index or "") + (product.speed_rating or "")]))
    query = f"{scope.brand} {spec} tyre price {country.name}"
    return discover(query, db, TIERS[scope.brand])


def discover(query, db, tier=None):
    month = datetime.now(timezone.utc).strftime("%Y-%m")
    digest = sha256(query.encode()).hexdigest()
    key = f"search:{month}:{digest}"
    if db.get_bind().dialect.name == "postgresql":
        db.execute(text("SELECT pg_advisory_xact_lock(:lock)"), {"lock": int(digest[:15], 16)})
    cached = db.get(Setting, key)
    if cached:
        return {**cached.value, "cached": True}
    if not settings.tavily_api_key:
        raise HTTPException(503, "Configure TAVILY_API_KEY to search.")
    try:
        request = Request("https://api.tavily.com/search", method="POST",
                          headers={"Authorization": "Bearer " + settings.tavily_api_key,
                                   "Content-Type": "application/json"},
                          data=json.dumps({"query": query, "search_depth": "basic",
                                           "max_results": 3, "include_answer": False}).encode())
        with urlopen(request, timeout=15) as response:
            payload = json.load(response)
        leads = [{"url": x["url"], "title": x.get("title", "")} for x in payload["results"]
                 if x.get("url", "").startswith(("https://", "http://"))]
    except (HTTPError, URLError, TimeoutError, KeyError, ValueError) as exc:
        raise HTTPException(502, "Search provider could not complete this request.") from exc
    result = {"query": query, "month": month, "leads": leads, "tier": tier}
    db.add(Setting(key=key, value=result))
    db.commit()
    return {**result, "cached": False}

@router.post("/catalogues/{code}")
def catalogues(code: str, db: Session = Depends(get_db)):
    country = db.scalar(select(Country).where(Country.code == code, Country.active))
    if not country:
        raise HTTPException(404, "Market unavailable")
    brands = " ".join(TIERS)
    return discover(f"{country.name} tyre distributor catalogue price list retail net prices {brands}", db)

@router.post("/offers/{code}/{brand}")
def collect_offers(code: str, brand: str, db: Session = Depends(get_db)):
    return run_pipeline(code, brand, db, "collect")


@router.post("/discover/{code}/{brand}")
def discover_sources(code: str, brand: str, db: Session = Depends(get_db)):
    return run_pipeline(code, brand, db, "discover")


@router.post("/extract/{code}/{brand}")
def extract_sources(code: str, brand: str, db: Session = Depends(get_db)):
    return run_pipeline(code, brand, db, "extract")


def run_pipeline(code, brand, db, stage, target=None):
    import re
    from app.db.models import Brand, PriceObservation
    from app.tools.verified_offers import extract, variant
    country = db.scalar(select(Country).where(Country.code == code, Country.active))
    company = db.scalar(select(Brand).where(Brand.name == brand))
    if not country or brand not in TIERS or not company:
        raise HTTPException(422, "Unknown market or competitor")
    specs = set()
    for p in db.scalars(select(Product).where(Product.size.is_not(None))):
        if p.load_index and p.speed_rating:
            specs.add((p.size,p.load_index.lstrip("0"),p.speed_rating.upper(),
                bool(re.search(r"\bXL\b",p.description,re.I)),
                bool(re.search(r"\b(?:RFT|ZP|RUN[- ]?FLAT)\b",p.description,re.I))))
    if target:
        specs.intersection_update([tuple(target)])
    if not specs:
        return {"count":0,"reason":"No products have a size, load index and speed rating"}
    today = datetime.now(timezone.utc).date()
    signature = sha256(repr(sorted(specs)).encode()).hexdigest()[:16]
    key = f"offers:v7:{today:%Y-%m}:{code}:{brand}:{signature}"
    if db.get_bind().dialect.name == "postgresql":
        db.execute(text("SELECT pg_advisory_xact_lock(:k)"),{"k":int(sha256(key.encode()).hexdigest()[:15],16)})
    source_key = key.replace("offers:", "source-batch:", 1)
    batch = db.get(Setting,source_key)
    cached = db.get(Setting,key)
    if cached and stage == "collect":
        return cached.value
    if stage == "extract" and batch is None:
        raise HTTPException(409,"Run source discovery for this market and brand first")
    example = next((s for s in sorted(specs) if s[0] == "205/55R16"),sorted(specs)[len(specs)//2])
    query = f'{brand} tyres "{example[0]}" {example[1]}{example[2]} {country.name} buy {country.currency} price' 
    def event(stage, status, **fields):
        audit_log.info(json.dumps(dict(stage=stage,status=status,country=code,brand=brand,**fields)))
    if batch is None:
        if not settings.tavily_api_key:
            raise HTTPException(503,"Search credential missing")
        event("search","started",query=query,product_specs=sorted(specs))
        from app.tools.market_sources import brand_seeds, domains, next_links
        allowed = domains(code)
        sizes = sorted({spec[0] for spec in specs})
        queries = [query] if len(sizes) == 1 else [
            f'{brand} tyres {country.name} {country.currency} price (' +
            " OR ".join(f'"{size}"' for size in sizes[start:start+5]) + ")"
            for start in range(0,len(sizes),5)]
        pages = []
        try:
            for size_query in queries:
                request = Request("https://api.tavily.com/search",method="POST",
                    headers={"Authorization":"Bearer "+settings.tavily_api_key,"Content-Type":"application/json"},
                    data=json.dumps({"query":size_query,"include_raw_content":True,"max_results":5,
                                     "search_depth":"basic","include_domains":allowed}).encode())
                with urlopen(request,timeout=40) as response:
                    pages.extend(json.load(response)["results"])
        except (HTTPError,URLError,HTTPProtocolError,TimeoutError,KeyError,ValueError) as exc:
            event("search","failed",error=type(exc).__name__)
            raise HTTPException(502,"Search provider unavailable; retry later") from exc
        pages = [{"url":page.get("url",""),"title":str(page.get("title") or "")[:300],
                  "raw_content":str(page.get("raw_content") or "")[:250000]}
                 for page in pages if isinstance(page,dict)]
        if not any(
                brand.casefold() in (p["title"]+" "+p["raw_content"]).casefold() and
                any(s.replace(" ","") in p["raw_content"].upper().replace(" ","") for s in sizes)
                for p in pages):
            phrase = ("pneus neufs prix vente en ligne" if code in {"CG","CD","DZ","TN","MA"}
                          else "شراء اطارات جديدة سعر الاطار" if code in {"AE","BH","IQ","JO","KW","LB","LY","OM","QA","SD"}
                          else "buy new car tyres online price per tyre")
            try:
                if phrase and len(phrase) <= 180:
                    retry = Request("https://api.tavily.com/search",method="POST",
                        headers={"Authorization":"Bearer "+settings.tavily_api_key,"Content-Type":"application/json"},
                        data=json.dumps({"query":f"{brand} {example[0]} {country.name} {country.currency} {phrase}",
                                         "max_results":5,"include_raw_content":True,"search_depth":"basic"}).encode())
                    with urlopen(retry,timeout=40) as response:
                        for page in json.load(response)["results"]:
                            if isinstance(page,dict) and page.get("url"):
                                pages.append({"url":page["url"],"title":str(page.get("title") or "")[:300],
                                              "raw_content":str(page.get("raw_content") or "")[:250000]})
            except Exception as exc:
                event("localized_search","unavailable",error=type(exc).__name__)
        frontier = pages[:]
        visited = {page["url"] for page in pages}
        for depth in (1, 2):
            links = next_links(frontier, allowed, visited, brand, specs)
            if depth == 1:
                seeds = [url for url in brand_seeds(code,brand) if url not in visited]
                links = list(dict.fromkeys(seeds + links))[:3]
            if not links:
                break
            visited.update(links)
            request = Request("https://api.tavily.com/extract", method="POST",
                headers={"Authorization":"Bearer "+settings.tavily_api_key,"Content-Type":"application/json"},
                data=json.dumps({"urls":links,"extract_depth":"basic","format":"markdown"}).encode())
            try:
                with urlopen(request,timeout=40) as response:
                    results = json.load(response)["results"]
            except (HTTPError,URLError,HTTPProtocolError,TimeoutError,KeyError,ValueError) as exc:
                event("deep_search","failed",depth=depth,error=type(exc).__name__)
                break
            frontier = [{"url":item["url"],"title":str(item.get("title") or "")[:300],
                         "raw_content":str(item.get("raw_content") or "")[:250000]}
                        for item in results if isinstance(item,dict) and item.get("url") in links]
            pages.extend(frontier)
        batch = Setting(key=source_key,value={"query":query,"country":code,"brand":brand,
                        "checked":today.isoformat(),"pages":pages})
        db.add(batch)
        db.commit()
        if db.get_bind().dialect.name == "postgresql":
            db.execute(text("SELECT pg_advisory_xact_lock(:k)"),{"k":int(sha256(key.encode()).hexdigest()[:15],16)})
            db.expire_all()
            cached=db.get(Setting,key)
    else:
        pages=batch.value["pages"]
    if stage == "discover":
        return {"query":batch.value["query"],"sources":[{"url":p["url"],"title":p["title"],
                "content_available":bool(p["raw_content"])} for p in pages]}
    if cached and stage == "collect":
        return cached.value
    event("discovery","completed",sources=len(pages))
    quotes=[]
    source_diagnostics=[]
    seen=set()
    fallback_used = False
    classified_call = False
    from app.tools.classifieds import classified, evidence
    from app.tools.firecrawl_page import local_candidate, scrape
    for page in pages:
        url=page.get("url","")
        if not url.startswith(("https://","http://")):
            event("url","rejected",reason="unsupported_scheme")
            continue
        reasons = {}
        offers = extract(page.get("raw_content") or "",url,code,country.currency,brand,TIERS,specs,country.name,page.get("title",""),reasons)
        provider = "tavily"
        scrape_status = "unused"
        if (not offers and not fallback_used and settings.firecrawl_api_key
                and brand.casefold() in (str(page.get("title",""))+" "+url).casefold()
                and local_candidate(url,code)):
            fallback_used = True
            body, final_url, scrape_status = scrape(url,settings.firecrawl_api_key)
            if body and local_candidate(final_url,code):
                # Evaluate both representations even when the first is large.
                for representation in body.split("\x1e"):
                    offers.extend(extract(representation,final_url,code,country.currency,brand,
                        TIERS,specs,country.name,"",reasons))
                url = final_url
                provider = "firecrawl"
            event("scrape",scrape_status,url=url)
        is_classified = classified(url)
        if is_classified and not offers and not classified_call and settings.anthropic_api_key:
            classified_call = True
            try:
                excerpt = evidence(page.get("raw_content") or "",brand)
                if excerpt:
                    offers = extract(excerpt,url,code,country.currency,brand,TIERS,specs,country.name,page.get("title",""),reasons)
                    provider = "classified_excerpt"
            except Exception as exc:
                event("classified_extraction","unavailable",error=type(exc).__name__)
        source_diagnostics.append({"url":url,"title":str(page.get("title",""))[:300],
            "content_available":bool(page.get("raw_content")),"matched":len(offers),"provider":provider,"scrape":scrape_status,"rejections":reasons})
        event("provider_content","received" if page.get("raw_content") else "missing",url=url)
        event("extraction","matched" if offers else "no_match",url=url,offers=len(offers),rejections=reasons)
        for spec,amount,quote in offers:
            flags = variant(quote)
            kind = "asking" if is_classified else "fitted" if "Fitted Price" in quote else "advertised"
            identity=(url,spec,flags,kind,amount)
            if identity in seen: continue
            seen.add(identity)
            prior=db.scalar(select(PriceObservation).where(PriceObservation.country_id==country.id,
                PriceObservation.brand_id==company.id,PriceObservation.size==spec[0],
                PriceObservation.load_index==spec[1],PriceObservation.speed_rating==spec[2],
                PriceObservation.category==flags,PriceObservation.price_type==kind,
                PriceObservation.currency==country.currency,PriceObservation.price==amount,
                PriceObservation.source_url==url,PriceObservation.collected_on==today))
            if prior is None:
                db.add(PriceObservation(country_id=country.id,brand_id=company.id,size=spec[0],
                    load_index=spec[1],speed_rating=spec[2],price=amount,currency=country.currency,
                    category=flags,price_type=kind,source_url=url,source_type="catalogue",collected_on=today,confidence="medium"))
            event("validation","accepted",spec=spec,price=amount,currency=country.currency,url=url)
            quotes.append({"url":url,"excerpt":quote})
    result={"count":len(quotes),"pages":len(pages),"evidence":quotes,"sources":source_diagnostics}
    if cached:
        cached.value=result
    else:
        db.add(Setting(key=key,value=result))
    db.commit()
    event("storage","committed",matched=len(quotes))
    return result

def enqueue_missing_hankook(db):
    """One checkpoint per distinct missing variant per active destination."""
    from app.db.models import Job
    import re
    from datetime import date
    if db.get_bind().dialect.name == "postgresql":
        db.execute(text("SELECT pg_advisory_xact_lock(39481024)"))
    specs = sorted({(p.size,p.load_index.lstrip("0"),p.speed_rating.upper(),
                bool(re.search(r"\bXL\b",p.description,re.I)),
                bool(re.search(r"\b(?:RFT|ZP|RUN[- ]?FLAT)\b",p.description,re.I)))
                for p in db.scalars(select(Product).where(Product.hankook_price.is_(None)))
                if p.size and p.load_index and p.speed_rating})
    markets = list(db.scalars(select(Country.code).where(Country.active).order_by(Country.code)))
    if not specs or not markets:
        return
    signature = sha256(repr((date.today().strftime("%Y-%m"),markets,specs)).encode()).hexdigest()
    for prior in db.scalars(select(Job).where(Job.job_type=="market_study").order_by(Job.id.desc())):
        if prior.payload.get("benchmark_signature")==signature and prior.status not in ("failed","paused","partial"):
            return
    pairs=[[market,"Hankook",spec] for spec in specs for market in markets]
    db.add(Job(job_type="market_study",payload={"pairs":pairs,"benchmark_signature":signature},status="queued",
               result={"checked":0,"offers":0,"failures":[]}))
    db.commit()


@router.post("/study")
def start_study(db: Session = Depends(get_db)):
    from app.db.models import Job
    if db.get_bind().dialect.name == "postgresql":
        db.execute(text("SELECT pg_advisory_xact_lock(39481024)"))
    job = db.scalar(select(Job).where(Job.job_type=="market_study", Job.status.in_(["queued","running"])).limit(1))
    if job is None:
        markets = list(db.scalars(select(Country.code).where(Country.active).order_by(Country.code)))
        pairs = [[market,brand] for brand in sorted(TIERS,key=lambda b:b!="Hankook") for market in markets]
        job = Job(job_type="market_study",payload={"pairs":pairs},status="queued",
                  result={"checked":0,"offers":0,"failures":[]})
        db.add(job)
        db.commit()
    return study_status(db)


@router.get("/study")
def study_status(db: Session = Depends(get_db)):
    from app.db.models import Job
    job = db.scalar(select(Job).where(Job.job_type=="market_study").order_by(Job.id.desc()).limit(1))
    if job is None:
        return {"status":"idle"}
    return {"id":job.id,"status":job.status,"total":len(job.payload["pairs"]),**(job.result or {})}

@router.get("/observations")
def observations(db: Session = Depends(get_db), include_listings: bool = False):
    """Expose observed prices independently of the optional FOB calculation inputs."""
    from app.db.models import Brand, PriceObservation
    stmt = (select(PriceObservation, Country.name, Brand.name)
            .join(Country, Country.id == PriceObservation.country_id)
            .join(Brand, Brand.id == PriceObservation.brand_id)
            .where(PriceObservation.excluded_reason.is_(None))
            .order_by(PriceObservation.collected_on.desc(), PriceObservation.id.desc()))
    rows = [{"id":p.id,"market":country,"brand":brand,"size":p.size,
             "rating":(p.load_index or "")+(p.speed_rating or ""),
             "amount":p.price,"currency":p.currency,"basis":p.price_type,
             "date":p.collected_on,"source":p.source_url}
            for p,country,brand in db.execute(stmt)]
    if include_listings:
        from pathlib import Path
        path = Path(__file__).resolve().parents[1] / "tools" / "indexed_prices.json"
        for i,(market,brand,model,size,rating,year,amount,currency,url) in enumerate(json.loads(path.read_text(encoding="utf-8")),1):
            rows.append(dict(id=-i,market=market,brand=brand,size=size,rating=rating,
                             amount=amount,currency=currency,basis="Indexed listing",date=None,
                             source=url,model=model))
    return rows
