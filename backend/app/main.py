import logging
import re
from contextlib import asynccontextmanager
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from app.config import BACKEND_ROOT, get_settings
from app.database import SessionLocal, engine
from app.routers import (
    announcements, attendance, auth, categories, dashboard, demo, documents, employees, engagement,
    leave, lifecycle, managers, messages, operations, organization, payroll, rules, workforce,
)
from app.services.constants import COMPANY_NAME, OFFICE_CITY

logger = logging.getLogger("rajevo.peoplehub")
logging.basicConfig(level=logging.INFO, format="%(levelname)s [%(name)s] %(message)s")

settings = get_settings()


def _redact_secrets(msg: str) -> str:
    redacted = re.sub(r"://([^:]+):([^@]+)@", r"://\1:***@", str(msg))
    if settings.MYSQL_PASSWORD:
        redacted = redacted.replace(settings.MYSQL_PASSWORD, "***")
    return redacted


@asynccontextmanager
async def lifespan(app: FastAPI):
    try:
        from app.services.demo_seed import ensure_core_reference_data
        db = SessionLocal()
        try:
            ensure_core_reference_data(db)
        finally:
            db.close()
    except Exception:
        pass
    yield


app = FastAPI(
    title=f"{settings.APP_NAME} API",
    description=f"Employee Management System for {COMPANY_NAME} ({OFFICE_CITY})",
    version="1.1.0",
    lifespan=lifespan,
)


@app.exception_handler(SQLAlchemyError)
async def sqlalchemy_exception_handler(request: Request, exc: SQLAlchemyError):
    logger.error(
        "Database error [%s] host=%s port=%s db=%s env_exists=%s detail=%s",
        type(exc).__name__,
        settings.MYSQL_HOST,
        settings.MYSQL_PORT,
        settings.MYSQL_DATABASE,
        (BACKEND_ROOT / ".env").exists(),
        _redact_secrets(exc),
    )
    return JSONResponse(
        status_code=503,
        content={"detail": "Database service is temporarily unavailable. Check MySQL connection settings in backend/.env."},
    )


cors_kwargs = {
    "allow_origins": settings.cors_origins_list,
    "allow_credentials": True,
    "allow_methods": ["*"],
    "allow_headers": ["*"],
}
if settings.ENVIRONMENT.lower() == "development":
    # Permit localhost and private LAN dev origins (192.168.x.x, 10.x.x.x, 172.16-31.x.x) on port 5173
    cors_kwargs["allow_origin_regex"] = (
        r"^http://(localhost|127\.0\.0\.1|192\.168\.\d+\.\d+|10\.\d+\.\d+\.\d+|172\.(1[6-9]|2\d|3[0-1])\.\d+\.\d+):5173$"
    )
app.add_middleware(CORSMiddleware, **cors_kwargs)

app.include_router(auth.router)
app.include_router(dashboard.router)
app.include_router(employees.router)
app.include_router(documents.router)
app.include_router(categories.router)
app.include_router(managers.router)
app.include_router(organization.router)
app.include_router(attendance.router)
app.include_router(leave.router)
app.include_router(payroll.router)
app.include_router(workforce.router)
app.include_router(operations.router)
app.include_router(engagement.router)
app.include_router(announcements.router)
app.include_router(rules.router)
app.include_router(lifecycle.router)
app.include_router(messages.router)
app.include_router(demo.router)


@app.get("/health", tags=["Health"])
def health_check():
    db_ok = False
    db_error = None
    try:
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
            db_ok = True
    except Exception:
        db_error = "Unable to connect to MySQL database. Verify MYSQL_PORT and MYSQL_PASSWORD in backend/.env."
    return {
        "status": "ok" if db_ok else "degraded",
        "app": settings.APP_NAME,
        "company": COMPANY_NAME,
        "office": OFFICE_CITY,
        "database_connected": db_ok,
        "database_name": settings.MYSQL_DATABASE,
        "database_host": settings.MYSQL_HOST,
        "database_port": settings.MYSQL_PORT,
        "env_file_found": (BACKEND_ROOT / ".env").exists(),
        "mysql_password_configured": bool(settings.MYSQL_PASSWORD),
        "database_error": db_error,
    }


@app.get("/", tags=["Health"])
def root():
    return {
        "app": settings.APP_NAME,
        "company": COMPANY_NAME,
        "office": OFFICE_CITY,
        "docs": "/docs",
        "health": "/health",
    }
