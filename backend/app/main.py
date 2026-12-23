from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

app = FastAPI(
    title="AquaConta Next API",
    version="0.1.0",
    description="API financiera y contable para empresas piscícolas.",
    docs_url="/api/docs",
    openapi_url="/api/openapi.json",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["https://aquaconta-next-web.onrender.com"],
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
    allow_headers=["Authorization", "Content-Type"],
)


@app.get("/api/v1/health", tags=["system"])
def health() -> dict[str, str]:
    return {"status": "ok", "service": "aquaconta-next-api", "version": "0.1.0"}


@app.get("/api/v1/system", tags=["system"])
def system_info() -> dict[str, str]:
    return {
        "name": "AquaConta Next",
        "environment": "production",
        "currency": "COP",
        "timezone": "America/Bogota",
        "integration_policy": "biofloc_read_only",
    }
