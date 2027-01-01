import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import JSONResponse

from . import db
from . import protect
from .config import settings
from .routers import admin, auth, booking, clinic, consult, jobs, payments, public, queue, support

logging.basicConfig(level=logging.INFO)


@asynccontextmanager
async def lifespan(_: FastAPI):
    db.pool()
    yield
    db.close_pool()


app = FastAPI(title="Universal Clinic OS", version="1.0", lifespan=lifespan,
              docs_url=None if settings().production else "/api/docs", redoc_url=None, openapi_url=None if settings().production else "/api/openapi.json")
app.add_middleware(GZipMiddleware, minimum_size=800)
app.add_middleware(CORSMiddleware, allow_origins=settings().cors_origins, allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
                   allow_headers=["Authorization", "Content-Type"], max_age=600)
app.middleware("http")(protect.guard)

for r in (auth, public, clinic, admin, booking, queue, consult, payments, jobs, support):
    app.include_router(r.router, prefix="/api")


@app.get("/api/health")
def health():
    with db.tx() as conn:
        conn.execute("SELECT 1")
    return {"ok": True}


@app.exception_handler(Exception)
async def unhandled(_: Request, exc: Exception):
    logging.exception("unhandled error")
    return JSONResponse({"detail": "something went wrong on our side, please try again"}, status_code=500)
