import asyncio
from io import BytesIO

import pytest
from httpx import ASGITransport, AsyncClient
from openpyxl import Workbook
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.auth import current_user
from app.db.models import Base, Product
from app.db.session import get_db
from app.main import app


@pytest.fixture
def database():
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    testing_sessions = sessionmaker(bind=engine, autoflush=False, autocommit=False)

    def override_db():
        with testing_sessions() as db:
            yield db

    app.dependency_overrides[get_db] = override_db
    app.dependency_overrides[current_user] = lambda: "admin"
    try:
        yield testing_sessions
    finally:
        app.dependency_overrides.clear()
        engine.dispose()


def workbook():
    wb = Workbook()
    sheet = wb.active
    sheet.append(["SKU", "Description", "FOB Price", "Weight", "Cost", "Stock"])
    sheet.append(["SKU-205", "Touring 205/55 R16 91V", 81.5, 9.8, 62, 250])
    content = BytesIO()
    wb.save(content)
    return content.getvalue()


def test_pricing_editor_and_destination_costs(database):
    from app.api.data import product_pricing,edit_prices,ProductPriceInputs
    from app.db.models import Country
    with database() as db:
        product = Product(code="X",description="205/55R16",size="205/55R16",weight_kg=8.9,currency="USD")
        db.add_all([product,Country(code="KE",name="Kenya",currency="KES",config={
            "freight_container":200,"tyres_container":100,"fees_per_tyre":1,"duty_pct":10,"logistics_currency":"USD"})])
        db.commit()
        edit_prices(product.id,ProductPriceInputs(hankook_price=62.70),db,"director")
        row, = product_pricing(db,"director","KE")
        assert (row["price"],row["cost"],row["margin"],row["landed"]) == (57.06,41.56,15.50,65.97)
        assert row["source"] == "Entered by director"


def test_account_change_invalidates_previous_session(database,monkeypatch):
    from app.auth import settings,hash_password
    monkeypatch.setattr(settings,"admin_password_hash",hash_password("initial-password"))
    monkeypatch.setattr(settings,"admin_username","director")
    del app.dependency_overrides[current_user]
    async def run():
        async with AsyncClient(transport=ASGITransport(app=app),base_url="http://test") as c:
            assert (await c.get("/api/reports/found.xlsx")).status_code==401
            assert (await c.post("/api/auth/login",json={"username":"director","password":"initial-password"})).status_code==200
            token=c.cookies.get("export_session")
            assert (await c.put("/api/auth/account",json={"username":"Ahmed Yousry","current_password":"initial-password","new_password":"updated-password"})).status_code==200
            assert (await c.get("/api/auth/me",headers={"Authorization":"Bearer "+token})).status_code==401
            assert (await c.post("/api/auth/login",json={"username":"Ahmed Yousry","password":"updated-password"})).status_code==200
    asyncio.run(run())


def test_excel_upload_persists_normalized_product(database):
    async def request():
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            return await client.post("/api/data/upload", files={
                "file": ("products.xlsx", workbook(),
                         "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
            })
    response = asyncio.run(request())
    assert response.status_code == 200
    body = response.json()
    assert body["row_count"] == 1
    assert body["products"][0]["size"] == "205/55R16"
    with database() as db:
        product = db.scalar(select(Product).where(Product.code == "SKU-205"))
        assert product is not None
        assert product.fob_price == 81.5
        assert product.stock_quantity == 250


def test_upload_refuses_unsupported_file_type(database):
    async def request():
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            return await client.post("/api/data/upload", files={"file": ("products.txt", b"a,b", "text/plain")})
    response = asyncio.run(request())
    assert response.status_code == 415

def test_csv_preview_commit_and_pricing(database):
    async def run():
        content = b"Code;Desc;Wt (kg);Hankook Price\nA;205/55R16 91V;8,9;62,70\nB;;1;1"
        files = {"file": ("client.csv", content, "text/csv")}
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            preview = await client.post("/api/data/upload?preview=true", files=files)
            assert preview.json()["valid"] == 1
            assert preview.json()["issues"][0]["row"] == 3
            assert (await client.get("/api/data/products")).json() == []
            saved = await client.post("/api/data/upload?skip_blocked=true", files=files)
            assert saved.json()["row_count"] == 1
            row, = (await client.get("/api/data/pricing")).json()
            assert (row["price"], row["cost"], row["margin"]) == (57.06, 41.56, 15.50)
    asyncio.run(run())
def test_export_formats_and_source_text(database):
    import asyncio
    from io import BytesIO
    from openpyxl import load_workbook
    from pptx import Presentation
    from httpx import ASGITransport, AsyncClient
    from app.main import app

    async def run():
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            files = {"file": ("prices.csv", b"Code,Desc,Hankook Price\nX,205/55R16 91V,62.70", "text/csv")}
            assert (await client.post("/api/data/upload", files=files)).is_success
            workbook = load_workbook(BytesIO((await client.get("/api/reports/prices.xlsx")).content))
            header, product = list(workbook["Price study"].values)
            assert dict(zip(header, product))["Proposed price"] == 57.06
            assert product[-1] == "prices.csv"
            slides = Presentation(BytesIO((await client.get("/api/reports/prices.pptx")).content))
            assert slides.slides[0].shapes[-1].table.cell(1, 0).text == "X"
            assert (await client.get("/api/reports/examples")).status_code == 404

    asyncio.run(run())

def test_collector_to_excel_and_cache(database, monkeypatch):
    import json
    from io import BytesIO
    from unittest.mock import MagicMock
    from openpyxl import load_workbook
    from app.api import research
    from app.api.reports import report
    from app.db.models import Brand, Country, Product, PriceObservation

    with database() as db:
        db.add_all([Country(code="AE", name="United Arab Emirates", currency="AED"),
                    Brand(name="Hankook"), Product(code="T",description="205/55R16 91V",
                    size="205/55R16",load_index="91",speed_rating="V")])
        db.commit()
        page = {"url":"https://test.ae/item","raw_content":"Hankook 205/55R16 91V AED 320"}
        snippet = {"url":"https://test.ae/snippet","content":page["raw_content"]}
        stream = MagicMock()
        stream.return_value.__enter__.return_value = BytesIO(json.dumps({"results":[page,page,snippet]}).encode())
        monkeypatch.setattr(research, "urlopen", stream)
        monkeypatch.setattr(research.settings, "tavily_api_key", "fixture")
        assert research.collect_offers("AE","Hankook",db)["count"] == 1
        assert research.collect_offers("AE","Hankook",db)["count"] == 1
        assert stream.call_count == 1
        assert db.query(PriceObservation).count() == 1
        workbook = load_workbook(BytesIO(report("xlsx",db,"admin").body), read_only=True)
        assert any(row[7:9] == (320,"AED") for row in workbook["Market prices"].values)
        assert any(row[-1] == page["url"] for row in workbook["References"].values)


@pytest.mark.parametrize("truncated",[False,True])
def test_provider_failure(database, monkeypatch,truncated):
    from http.client import IncompleteRead
    from urllib.error import URLError
    from unittest.mock import Mock
    from fastapi import HTTPException
    from app.api import research
    from app.db.models import Brand, Country, Product, Setting
    with database() as db:
        db.add_all([Country(code="AE",name="UAE",currency="AED"),Brand(name="Hankook"),
                    Product(code="A",description="tyre",size="205/55R16",load_index="91",speed_rating="V")])
        db.commit()
        monkeypatch.setattr(research.settings,"tavily_api_key","fixture")
        monkeypatch.setattr(research,"urlopen",Mock(side_effect=IncompleteRead(b"partial") if truncated else URLError("offline")))
        with pytest.raises(HTTPException) as error:
            research.collect_offers("AE","Hankook",db)
        assert error.value.status_code == 502
        assert db.query(Setting).count() == 0

def test_home_keeps_fitted_reference_separate_from_fob(database):
    from datetime import date
    from app.db.models import Country, Brand, Product, PriceObservation
    from app.api.data import product_pricing
    with database() as db:
        country = Country(code="AE",name="United Arab Emirates",currency="AED")
        brand = Brand(name="Hankook")
        product = Product(code="T",description="205/55R16 91V",size="205/55R16",
                          load_index="91",speed_rating="V",currency="USD",fob_price=60)
        db.add_all([country,brand,product])
        db.flush()
        db.add(PriceObservation(country_id=country.id,brand_id=brand.id,size=product.size,
               load_index="91",speed_rating="V",category="xl=0;runflat=0",price=404.04,
               currency="AED",price_type="fitted",source_url="https://shop.ae/product",
               source_type="catalogue",collected_on=date.today(),confidence="medium"))
        db.commit()
        row, = product_pricing(db,"admin","AE")
        assert row["fitted_reference"] == "404.04 AED"
        assert (row["current_fob"],row["currency"],row["price"]) == (60,"USD",None)
        product.hankook_price = 62.7
        db.commit()
        assert product_pricing(db,"admin","AE")[0]["price"] == 57.06
        assert product_pricing(db,"admin","KE")[0]["fitted_reference"] is None

def test_variants_at_same_amount_are_persisted_separately(database,monkeypatch):
    import json
    from io import BytesIO
    from unittest.mock import MagicMock
    from app.api import research
    from app.db.models import Country, Brand, Product, PriceObservation
    with database() as db:
        db.add_all([Country(code="AE",name="UAE",currency="AED"), Brand(name="Hankook")])
        for rating in ["91","94"]:
            db.add(Product(code=rating,description="205/55R16",size="205/55R16",
                           load_index=rating,speed_rating="V",currency="AED"))
        db.commit()
        page={"url":"https://shop.ae/list","raw_content":"Hankook 205/55R16 91V AED 320\nHankook 205/55R16 94V AED 320"}
        provider=MagicMock()
        provider.return_value.__enter__.return_value=BytesIO(json.dumps({"results":[page]}).encode())
        monkeypatch.setattr(research,"urlopen",provider)
        monkeypatch.setattr(research.settings,"tavily_api_key","test")
        assert research.collect_offers("AE","Hankook",db)["count"]==2
        assert db.query(PriceObservation).count()==2

def test_durable_research_resume(database,monkeypatch):
    from app.api.research import start_study,study_status
    from app.jobs import scheduler
    from app.db.models import Country
    monkeypatch.setattr(scheduler,"SessionLocal",database)
    monkeypatch.setattr(scheduler,"collect_offers",lambda code,brand,data:{"count":1})
    with database() as db:
        db.add(Country(code="AE",name="UAE",currency="AED"))
        db.commit()
        first=start_study(db)
        assert first["id"]==start_study(db)["id"]
        assert first["total"]==7
    for _ in range(8): assert scheduler.advance()
    assert not scheduler.advance()
    with database() as db:
        assert study_status(db)["offers"]==7
        assert study_status(db)["status"]=="completed"

def test_firecrawl_fallback_persists_retrieved_offer(database,monkeypatch):
    import json
    from io import BytesIO
    from unittest.mock import MagicMock
    from app.api import research
    from app.tools import firecrawl_page
    from app.db.models import Brand, Country, Product, PriceObservation
    with database() as db:
        db.add_all([Country(code="KE",name="Kenya",currency="KES"),Brand(name="Hankook"),
                    Product(code="T",description="205/55R16",size="205/55R16",load_index="91",speed_rating="V")])
        db.commit()
        url="https://dealer.co.ke/hankook/tyre"
        source=MagicMock()
        source.return_value.__enter__.return_value=BytesIO(json.dumps({"results":[{"url":url,"title":"Hankook"}]}).encode())
        monkeypatch.setattr(research,"urlopen",source)
        monkeypatch.setattr(research.settings,"tavily_api_key","test")
        monkeypatch.setattr(research.settings,"firecrawl_api_key","test")
        fetch=MagicMock(return_value=("Hankook 205/55R16 91V KES 12300",url,"received"))
        monkeypatch.setattr(firecrawl_page,"scrape",fetch)
        for _ in range(2):
            result=research.collect_offers("KE","Hankook",db)
            assert result["sources"][0]["provider"]=="firecrawl"
        fetch.assert_called_once()
        assert db.query(PriceObservation).one().price==12300

def test_missing_benchmark_targets_every_variant_once(database):
    from app.api.research import enqueue_missing_hankook
    from app.db.models import Country, Product, Job
    with database() as db:
        db.add(Country(code="AE",name="UAE",currency="AED"))
        for code,size,reference in [("A","205/55R16",None),("B","205/55R16",None),("C","225/45R17",None),("D","215/55R17",55)]:
            db.add(Product(code=code,size=size,description=size,load_index="91",speed_rating="V",hankook_price=reference))
        db.commit()
        enqueue_missing_hankook(db)
        enqueue_missing_hankook(db)
        pairs=db.query(Job).one().payload["pairs"]
        assert {pair[2][0] for pair in pairs}=={"205/55R16","225/45R17"}
        assert len(pairs)==2
