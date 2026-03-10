"""NexusERP FastAPI Application"""
from contextlib import asynccontextmanager
from fastapi import FastAPI, Request, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
import structlog
import sentry_sdk

from app.core.config import settings
from app.api.v1.routes import auth, accounts, journals, customers, invoices, bsc, budget, imports, users, bpm, finance

logger = structlog.get_logger()

if settings.SENTRY_DSN:
    sentry_sdk.init(dsn=settings.SENTRY_DSN, traces_sample_rate=0.2)


@asynccontextmanager
async def lifespan(app: FastAPI):
    logger.info("nexuserp.startup", version=settings.APP_VERSION)
    yield
    logger.info("nexuserp.shutdown")


app = FastAPI(
    title="NexusERP API",
    version=settings.APP_VERSION,
    docs_url="/api/docs",
    redoc_url="/api/redoc",
    openapi_url="/api/openapi.json",
    lifespan=lifespan,
)

# ── CORS ──────────────────────────────────────────────────────────────────────
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.ALLOWED_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# ── Request ID middleware ──────────────────────────────────────────────────────
import uuid as _uuid

@app.middleware("http")
async def request_id_middleware(request: Request, call_next):
    request_id = str(_uuid.uuid4())
    response = await call_next(request)
    response.headers["X-Request-ID"] = request_id
    return response


# ── Global error handler ──────────────────────────────────────────────────────
@app.exception_handler(Exception)
async def global_exception_handler(request: Request, exc: Exception):
    logger.error("unhandled_exception", path=request.url.path, error=str(exc))
    return JSONResponse(
        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        content={"detail": "Error interno del servidor"},
    )


# ── Routes ─────────────────────────────────────────────────────────────────────
prefix = "/api/v1"
app.include_router(auth.router, prefix=prefix + "/auth", tags=["Auth"])
app.include_router(users.router, prefix=prefix + "/users", tags=["Usuarios"])
app.include_router(accounts.router, prefix=prefix + "/accounts", tags=["Plan de Cuentas"])
app.include_router(journals.router, prefix=prefix + "/journals", tags=["Libro Diario"])
app.include_router(customers.router, prefix=prefix + "/customers", tags=["Clientes"])
app.include_router(invoices.router, prefix=prefix + "/invoices", tags=["Facturas"])
app.include_router(bsc.router, prefix=prefix + "/bsc", tags=["BSC & KPIs"])
app.include_router(budget.router, prefix=prefix + "/budget", tags=["Presupuesto"])
app.include_router(imports.router, prefix=prefix + "/import", tags=["Importación"])
app.include_router(bpm.router, prefix=prefix + "/bpm", tags=["BPM — Procesos"])
app.include_router(finance.router, prefix=prefix + "/finance", tags=["Finance — Módulo Completo"])


@app.get("/api/health")
async def health():
    return {"status": "ok", "version": settings.APP_VERSION}
