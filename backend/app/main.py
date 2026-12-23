import os

import psycopg
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware\nfrom psycopg.rows import dict_row

app = FastAPI(
    title="AquaConta Next API",
    version="0.2.0",
    description="API financiera y contable para empresas piscícolas.",
    docs_url="/api/docs",
    openapi_url="/api/openapi.json",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "https://aquaconta-next-web-v2.onrender.com",
        "https://aquaconta-next-web.onrender.com",
    ],
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
    allow_headers=["Authorization", "Content-Type"],
)


@app.get("/", tags=["system"])
def root() -> dict[str, str]:
    return {"name": "AquaConta Next API", "docs": "/api/docs", "health": "/api/v1/health"}


@app.get("/api/v1/health", tags=["system"])
def health() -> dict[str, str]:
    database_url = os.getenv("DATABASE_URL")
    if not database_url:
        raise HTTPException(status_code=503, detail="DATABASE_URL is not configured")
    try:
        with psycopg.connect(database_url, connect_timeout=8) as connection:
            with connection.cursor() as cursor:
                cursor.execute("SELECT current_database(), current_user")
                database_name, _ = cursor.fetchone()
    except psycopg.Error as exc:
        raise HTTPException(status_code=503, detail="Database connection unavailable") from exc

    return {
        "status": "ok",
        "service": "aquaconta-next-api",
        "version": "0.2.0",
        "database": database_name,
    }


@app.get("/api/v1/account-templates", tags=["accounting"])
def list_account_templates(version: str = "AQUA-1") -> dict[str, object]:
    database_url = os.getenv("DATABASE_URL")
    if not database_url:
        raise HTTPException(status_code=503, detail="DATABASE_URL is not configured")
    try:
        with psycopg.connect(database_url, connect_timeout=8, row_factory=dict_row) as connection:
            with connection.cursor() as cursor:
                cursor.execute(
                    """
                    SELECT code, name, nature, parent_code, allow_posting, display_order
                    FROM account_templates
                    WHERE template_version = %s
                    ORDER BY display_order, code
                    """,
                    (version,),
                )
                accounts = cursor.fetchall()
    except psycopg.Error as exc:
        raise HTTPException(status_code=503, detail="Account template unavailable") from exc
    if not accounts:
        raise HTTPException(status_code=404, detail="Account template not found")
    return {"template_version": version, "accounts": accounts}


@app.get("/api/v1/system", tags=["system"])
def system_info() -> dict[str, str]:
    return {
        "name": "AquaConta Next",
        "environment": os.getenv("APP_ENV", "development"),
        "currency": os.getenv("CURRENCY", "COP"),
        "timezone": os.getenv("TIMEZONE", "America/Bogota"),
        "integration_policy": "biofloc_read_only",
    }
