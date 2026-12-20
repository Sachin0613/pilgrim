"""ReconcileIQ backend — FastAPI application."""
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.core.config import get_settings

app = FastAPI(
    title="ReconcileIQ",
    version="1.0.0",
    description="Payment reconciliation & financial operations platform",
)

settings = get_settings()
origins = [o.strip() for o in settings.cors_origins.split(",") if o.strip()]
app.add_middleware(
    CORSMiddleware,
    allow_origins=origins or ["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)

from app.api import dashboard, imports, reconciliation, exceptions_api, webhooks, reports  # noqa: E402

app.include_router(dashboard.router)
app.include_router(imports.router)
app.include_router(reconciliation.router)
app.include_router(exceptions_api.router)
app.include_router(webhooks.router)
app.include_router(reports.router)


@app.get("/")
def root():
    return {
        "service": "reconcileiq-api",
        "docs": "/docs",
        "health": "/api/v1/health",
    }


@app.get("/api/v1/health")
def health():
    return {"status": "ok", "service": "reconcileiq-api"}


@app.get("/api/v1/ready")
def ready():
    from app.core.database import get_engine
    from sqlalchemy import text
    try:
        with get_engine().connect() as conn:
            conn.execute(text("SELECT 1"))
        return {"status": "ready", "database": "connected"}
    except Exception as exc:
        return {"status": "degraded", "database": str(exc)[:200]}
