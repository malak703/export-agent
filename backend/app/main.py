from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.config import settings
from app.api.data import router as data_router
from app.auth import router as auth_router
from app.api.finance import router as finance_router
from app.api.settings import router as settings_router

app = FastAPI(title=settings.app_name, version="0.1.0", docs_url=None,redoc_url=None,openapi_url=None)
app.add_middleware(
    CORSMiddleware,
    allow_origins=[origin.strip() for origin in settings.cors_origins.split(",") if origin.strip()],
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
    allow_headers=["Content-Type", "Authorization"],
)
app.include_router(data_router)
app.include_router(auth_router)
app.include_router(finance_router)
app.include_router(settings_router)


@app.get("/api/health", tags=["system"])
def health() -> dict[str, str]:
    return {"status": "ok", "service": "api"}


@app.get("/api/", tags=["system"])
def api_root() -> dict[str, str]:
    return {"name": settings.app_name, "status": "ok"}

from app.api.research import router as research_router
app.include_router(research_router)
from app.api.reports import router as reports_router
app.include_router(reports_router)
