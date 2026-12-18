import asyncio
import json
import logging
import time
from collections import Counter
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import ValidationError
from sqlalchemy.exc import IntegrityError, StatementError

from . import ai as ai
from .db import engine, env, new, prod, s
from .engine import redis, scan
from .execution_api import socket
from .intake import api
from .integrations import DeliveryError
from .templates import seed

logger = logging.getLogger(__name__)
logging.basicConfig(level=env("LOG_LEVEL", "INFO"), format="%(message)s")
for name in ["httpx", "httpcore", "openai", "uvicorn.access"]:
    logging.getLogger(name).disabled = True


async def local():
    while True:
        try:
            await asyncio.to_thread(scan.run)
        except Exception:
            logger.error('{"event":"scan_failed"}')
        await asyncio.sleep(10)


@asynccontextmanager
async def lifespan(app):
    seed()
    task = None if redis else asyncio.create_task(local())
    yield
    if task:
        task.cancel()


app = FastAPI(title="P8P — বাংলা অটোমেটেড টুল", lifespan=lifespan)
app.include_router(api)
app.websocket("/ws/executions/{id}")(socket)
origins = (env("ALLOWED_ORIGINS") or "http://localhost:3000,http://127.0.0.1:3000").split(",")
app.add_middleware(
    CORSMiddleware,
    allow_origins=origins,
    allow_methods=["GET", "POST", "PATCH", "DELETE"],
    allow_headers=[
        "Content-Type",
        "Authorization",
        "X-Workspace",
        "Idempotency-Key",
        "X-Webhook-Secret",
    ],
)
limits = Counter()


@app.middleware("http")
async def guard(request: Request, call_next):
    rid = new()
    if request.method != "OPTIONS":
        minute = int(time.time() / 60)
        key = f"limit:{minute}:{request.client.host if request.client else 'local'}"
        if redis:

            async def count():
                return await asyncio.to_thread(
                    lambda: redis.pipeline().incr(key).expire(key, 90).execute()[0]
                )

            n = await count()
        else:
            if len(limits) > 10000:
                limits.clear()
            limits[key] += 1
            n = limits[key]
        if n > 300:
            return JSONResponse({"detail": "Rate limit exceeded"}, 429)
        if request.method in ["POST", "PATCH"] and (
            not request.headers.get("content-length", "").isdigit()
            or int(request.headers["content-length"]) > 500000
        ):
            return JSONResponse({"detail": "Send a bounded JSON payload"}, 413)
    r = await call_next(request)
    r.headers["X-Request-ID"] = rid
    r.headers["Cache-Control"] = "no-store"
    if prod:
        logger.info(json.dumps({"request_id": rid, "status": r.status_code}))
    return r


@app.exception_handler(ValueError)
@app.exception_handler(KeyError)
@app.exception_handler(ValidationError)
@app.exception_handler(RequestValidationError)
@app.exception_handler(StatementError)
@app.exception_handler(DeliveryError)
async def invalid(request, e):
    if isinstance(e, IntegrityError):
        return JSONResponse({"detail": "A matching record already exists or was changed"}, 409)
    msg = (
        str(e)[:200]
        if type(e) in [ValueError, DeliveryError]
        else "Invalid input. Check field types, IDs and required values."
    )
    return JSONResponse({"detail": msg}, 422)


@app.get("/api/v1/health")
def health():
    return {"ok": True}


@app.get("/api/v1/ready")
def ready():
    with engine.connect() as c:
        c.execute(s.text("SELECT 1"))
    if redis:
        redis.ping()
    return health()
