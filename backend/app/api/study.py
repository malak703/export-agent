from openpyxl.cell import WriteOnlyCell
from sqlalchemy import select
from app.db.models import Country, Brand, PriceObservation, Setting
from app.api.research import TIERS


def append_values(sheet, values, formulas=()):
    cells = []
    for value in values:
        cell = WriteOnlyCell(sheet, value=value)
        if isinstance(value, str):
            cell.data_type = "s"
        cells.append(cell)
    sheet.append(cells + list(formulas))


def append_study(book, db, rows):
    markets = list(db.scalars(select(Country).where(Country.active).order_by(Country.name)))
    prices = book.create_sheet("Market prices")
    prices.freeze_panes = "C2"
    prices.append(["Market", "Brand", "Tier", "Size", "Load index", "Speed", "Price type", "Price", "Currency", "Date", "Reference"])
    references = []
    comparable = []
    observations = db.execute(select(PriceObservation, Country.name, Brand.name)
        .join(Country, Country.id == PriceObservation.country_id)
        .join(Brand, Brand.id == PriceObservation.brand_id)
        .where(Country.active, PriceObservation.excluded_reason.is_(None))
        .order_by(Country.name, Brand.name, PriceObservation.size))
    import logging
    import json
    exported = 0
    covered = set()
    for obs, country, brand in observations:
        if brand not in TIERS:
            continue
        exported += 1
        if obs.price > 0:
            comparable.append((obs,country,brand))
        covered.add((country, brand))
        ref = f"P{obs.id}"
        append_values(prices, [country, brand, TIERS[brand], obs.size, obs.load_index, obs.speed_rating,
            obs.price_type, obs.price, obs.currency, obs.collected_on, ref])
        references.append([ref, "Price observation", country, brand, obs.source_url])
    for country in markets:
        for brand, tier in TIERS.items():
            if (country.name, brand) not in covered:
                append_values(prices, [country.name, brand, tier, None,None,None,"No price recorded"])
    from app.calculations.retail_study import monthly_comparisons
    trends = book.create_sheet("Monthly comparisons")
    trends.freeze_panes = "C2"
    trends.append(["Market","Size","Load","Speed","Variant","Currency","Basis","Month","Brand",
                   "Offers used","Outliers excluded","Median (local)","Median (USD)","Hankook (local)",
                   "Difference vs Hankook (%)","Previous observed month","Price movement (%)","Alert"])
    for values in monthly_comparisons(comparable,{m.name:m for m in markets}):
        append_values(trends,values)
    profit = book.create_sheet("Profit margins")
    profit.append(["Code","Currency","Our price","Cost","Profit per tyre","Margin %"])
    mix = book.create_sheet("Order mix")
    mix.append(["Code","Currency","Our price","Profit per tyre","Order quantity (input)","Sales","Profit"])
    landed = book.create_sheet("Landed cost")
    landed.append(["Market","Code","Currency","Unit price","Freight per tyre","Duty rate (fraction of CIF)","Fees per tyre","Landed before VAT","Price basis"])
    for i,r in enumerate(rows,2):
        append_values(profit,[r["code"],r["currency"],r["price"],r["cost"],r["margin"],100*r["margin"]/r["price"] if r["price"] and r["margin"] is not None else None])
        append_values(mix,[r["code"],r["currency"],r["price"],r["margin"],None], [f'=IF(COUNT(C{i},E{i})=2,C{i}*E{i},"")',f'=IF(COUNT(D{i},E{i})=2,D{i}*E{i},"")'])
        # Write-only worksheets need formula cells included in their original row.
    if rows:
        last = len(rows)+1
        for currency in sorted({r["currency"] for r in rows if r["currency"]}):
            key = currency.replace('"','""')
            qty = f'SUMIF(B2:B{last},"{key}",E2:E{last})'
            sales = f'SUMIF(B2:B{last},"{key}",F2:F{last})'
            mix.append(["Average selling price",currency,None,None,None,
                f'=IFERROR(IF(COUNTIFS(B2:B{last},"{key}",E2:E{last},">0",C2:C{last},"")=0,{sales}/{qty},""),"")'])
    landed_row = 1
    from app.api.data import product_pricing
    for market in markets:
        config = market.config or {}
        for r in product_pricing(db,"report",market.code):
            landed_row += 1
            i = landed_row
            freight = config.get("freight_container")
            capacity = config.get("tyres_container")
            duty = config.get("duty_pct")
            compatible = r["currency"]==config.get("logistics_currency")
            vals = [market.name,r["code"],r["currency"],r["price"] if r["price"] is not None else r["current_fob"],
                    freight/capacity if compatible and isinstance(freight,(float,int)) and isinstance(capacity,(float,int)) and capacity>0 else None,
                    duty/100 if compatible and isinstance(duty,(float,int)) else None,
                    config.get("fees_per_tyre") if compatible else None]
            cells = [WriteOnlyCell(landed,value=v) for v in vals]
            for c in cells:
                if isinstance(c.value,str): c.data_type="s"
            landed.append(cells+[f'=IF(COUNT(D{i}:G{i})=4,(D{i}+E{i})*(1+F{i})+G{i},"")',r["landed_basis"]])
    from app.db.models import Product
    coverage = book.create_sheet("Coverage by product")
    coverage.freeze_panes = "D2"
    coverage.append(["Market","Brand","Product","Size","Load index","Speed","Matching records"])
    from app.tools.verified_offers import variant
    from collections import Counter
    counts = Counter((market_id,brand_name,size,load,speed,category) for market_id,brand_name,size,load,speed,category
                     in db.execute(select(PriceObservation.country_id,Brand.name,PriceObservation.size,
                        PriceObservation.load_index,PriceObservation.speed_rating,PriceObservation.category)
                        .join(Brand,Brand.id==PriceObservation.brand_id).where(PriceObservation.excluded_reason.is_(None))))
    products = list(db.scalars(select(Product).order_by(Product.code)))
    sheet_number=1
    written=1
    for market in markets:
        for brand in TIERS:
            for product in products:
                if written >= 1000000:
                    sheet_number += 1
                    coverage = book.create_sheet(f"Coverage {sheet_number}")
                    coverage.append(["Market","Brand","Product","Size","Load index","Speed","Matching records"])
                    written=1
                key=(market.id,brand,product.size,product.load_index,product.speed_rating,variant(product.description))
                append_values(coverage,[market.name,brand,product.code,product.size,product.load_index,product.speed_rating,counts[key]])
                written+=1
    from pathlib import Path
    indexed = book.create_sheet("Public listings")
    indexed.freeze_panes = "D2"
    indexed.append(["Market","Brand","Model","Size","Rating","Manufacture year","Advertised price","Currency","Verification","Reference"])
    snapshots = Path(__file__).resolve().parents[1] / "tools" / "indexed_prices.json"
    source_ids = {}
    for *details, url in json.loads(snapshots.read_text(encoding="utf-8")):
        if url not in source_ids:
            source_ids[url] = f"WEB-{len(source_ids) + 1}"
            references.append([source_ids[url],"Indexed seller listing",details[0],details[1],url])
        append_values(indexed, [*details, "Search index only; stock unconfirmed", source_ids[url]])
    indexed.auto_filter.ref = f"A1:J{len(json.loads(snapshots.read_text(encoding='utf-8'))) + 1}"
    refs = book.create_sheet("References")
    refs.append(["ID","Kind","Market or query","Brand or title","Source"])
    for values in references: append_values(refs, values)
    for name in sorted({r["source"] for r in rows if r["source"]}):
        append_values(refs,[None,"Uploaded workbook",None,None,name])
    for entry in db.scalars(select(Setting).where(Setting.key.like("search:%"))):
        for lead in entry.value.get("leads",[]):
            append_values(refs,[None,"Search lead",entry.value.get("query"),lead.get("title"),lead.get("url")])

    logging.getLogger("uvicorn.error").info(json.dumps(dict(stage="export_rows",status="written",price_observations=exported,products=len(rows))))
