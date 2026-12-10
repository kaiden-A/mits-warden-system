from contextlib import asynccontextmanager
from urllib.parse import urlparse

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.config import settings
from app.database import get_engine
from app.routers import analytics, auth, cycles, dashboard, iam, reports, roster, wardens


@asynccontextmanager
async def lifespan(app: FastAPI):
    engine = get_engine()
    async with engine.begin():
        pass
    yield
    await engine.dispose()


app = FastAPI(
    title="Log Tugas API",
    description="Warden Duty Report Management System",
    version="0.2.0",
    lifespan=lifespan,
)

# The browser normally talks to the Next origin, which proxies /api to this
# service. Keep CORS narrow for local tooling.
app.add_middleware(
    CORSMiddleware,
    allow_origins=[settings.WEB_ORIGIN.rstrip("/")],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


def _origin(value: str | None) -> str:
    if not value:
        return ""
    try:
        parts = urlparse(value)
    except ValueError:
        return ""
    if not parts.scheme or not parts.netloc:
        return ""
    return f"{parts.scheme}://{parts.netloc}".rstrip("/")


@app.middleware("http")
async def security_headers(request: Request, call_next):
    if request.method in {"POST", "PUT", "PATCH", "DELETE"}:
        source = request.headers.get("origin") or request.headers.get("referer")
        if source and _origin(source) != _origin(settings.WEB_ORIGIN):
            return JSONResponse(
                {"detail": "Permintaan tidak sah."},
                status_code=403,
            )

    response = await call_next(request)
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
    if request.url.path.startswith("/api/auth"):
        response.headers["Cache-Control"] = "no-store"
    return response


app.include_router(auth.router, prefix="/api")
app.include_router(wardens.router, prefix="/api")
app.include_router(iam.router, prefix="/api")
app.include_router(roster.router, prefix="/api")
app.include_router(cycles.router, prefix="/api")
app.include_router(reports.router, prefix="/api")
app.include_router(dashboard.router, prefix="/api")
app.include_router(analytics.router, prefix="/api")


@app.get("/api/health")
async def health():
    return {"status": "ok"}
