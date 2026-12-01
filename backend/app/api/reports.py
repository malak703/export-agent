from io import BytesIO

from fastapi import APIRouter, Depends
from fastapi.responses import Response
from openpyxl import Workbook
from openpyxl.cell import WriteOnlyCell
from sqlalchemy.orm import Session
from typing import Literal

from app.api.data import product_pricing
from app.auth import current_user
from app.db.session import get_db

router = APIRouter(prefix="/api/reports")
COLUMNS = {"code": "Code", "size": "Size", "currency": "Currency", "reference": "Hankook reference",
           "current_fob": "Our current FOB", "price": "Proposed price", "cost": "Unit cost", "margin": "Margin / tyre", "source": "Source workbook"}


@router.get("/prices.{extension}")
def report(extension: Literal["xlsx", "pptx"], db: Session = Depends(get_db), user: str = Depends(current_user)):
    rows = product_pricing(db, user)
    output = BytesIO()
    if extension == "xlsx":
        book = Workbook(write_only=True)
        sheet = book.create_sheet("Price study")
        sheet.freeze_panes = "C2"
        for col in "ABCDEFGH":
            sheet.column_dimensions[col].width = 28 if col in "AH" else 20
        sheet.append(list(COLUMNS.values()))
        for row in rows:
            cells = []
            for key in COLUMNS:
                value = row[key]
                cell = WriteOnlyCell(sheet, value=value)
                if isinstance(value, str):
                    cell.data_type = "s"
                cells.append(cell)
            sheet.append(cells)
        notes = book.create_sheet("Notes")
        from app.api.settings import pricing_rules
        rules = pricing_rules(db,user)
        notes.append([f"Proposed price uses a {rules['discount_pct']:g}% discount to Hankook."])
        notes.append([f"Missing USD cost uses weight in kg × {rules['cost_per_kg']:g}."])
        from app.api.study import append_study
        append_study(book, db, rows)
        book.save(output)
        mime = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    else:
        try:
            from pptx import Presentation
            from pptx.util import Inches, Pt
        except ImportError as exc:
            from fastapi import HTTPException
            raise HTTPException(503, "PowerPoint export dependency is being installed.") from exc
        deck = Presentation()
        for start in range(0, max(1, len(rows)), 10):
            page = rows[start:start+10]
            slide = deck.slides.add_slide(deck.slide_layouts[5])
            slide.shapes.title.text = "Tyre price study"
            keys = ["code","size","currency","reference","price","cost","margin"]
            table = slide.shapes.add_table(len(page)+1,len(keys), Inches(.25), Inches(1.5),
                                           Inches(9.5), Inches(.42*(len(page)+1))).table
            for i, values in enumerate([[COLUMNS[k] for k in keys]] + [[r[k] for k in keys] for r in page]):
                for j, value in enumerate(values):
                    cell = table.cell(i,j)
                    cell.text = str(value) if value is not None else "—"
                    cell.text_frame.paragraphs[0].font.size = Pt(12)
        from app.api.research import observations
        from collections import Counter
        from pptx.chart.data import CategoryChartData
        from pptx.enum.chart import XL_CHART_TYPE
        records = observations(db)
        if records:
            slide = deck.slides.add_slide(deck.slide_layouts[5])
            slide.shapes.title.text = "Recorded competitor offers by market"
            counts = Counter(r["market"] for r in records)
            chart = CategoryChartData()
            chart.categories = list(counts)
            chart.add_series("Recorded offers",list(counts.values()))
            slide.shapes.add_chart(XL_CHART_TYPE.BAR_CLUSTERED, Inches(.7), Inches(1.6), Inches(8.6), Inches(4.8), chart)
        deck.save(output)
        mime = "application/vnd.openxmlformats-officedocument.presentationml.presentation"
    return Response(output.getvalue(), media_type=mime, headers={"Content-Disposition": f'attachment; filename="price-study.{extension}"'})


@router.get("/found.xlsx")
def found_download(db: Session=Depends(get_db),user: str=Depends(current_user)):
    from app.api.research import observations
    from app.api.study import append_values
    from app.db.models import Setting
    from sqlalchemy import select
    book = Workbook(write_only=True)
    sheet = book.create_sheet("Found prices")
    sheet.append(["Market","Brand","Seller description or specification","Price","Currency","Source","Status","Date"])
    written = set()
    for entry in db.scalars(select(Setting).where(Setting.key.like("retail-found:%")).order_by(Setting.key)):
        for row in entry.value.get("found",[]):
            append_values(sheet,row)
            written.add((row[0],row[1],row[3],row[4],row[5],row[7]))
    for r in observations(db,True):
        if (r["market"],r["brand"],r["amount"],r["currency"],r["source"],str(r["date"])) in written:
            continue
        append_values(sheet,[r["market"],r["brand"]," ".join(filter(None,[r.get("model"),r["size"],r["rating"]])),
                             r["amount"],r["currency"],r["source"],r["basis"],r["date"]])
    data = BytesIO()
    book.save(data)
    return Response(data.getvalue(),media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    headers={"Content-Disposition":'attachment; filename="found-prices.xlsx"'})
