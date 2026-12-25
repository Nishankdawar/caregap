import time
import uuid
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

from app import admin_tables, db, logs
from app.api import router

logs.setup()
DESCRIPTION = """
Merges member exports and a claims feed into one record per member, and serves a consent-aware call list.

**Keys:** press **Authorize** and paste an API key. In the public demo most calls work without one.
The data is made up.
"""

app = FastAPI(title="caregap API", version="1.0.0", description=DESCRIPTION)
app.include_router(router)
app.include_router(admin_tables.router)


@app.middleware("http")
async def request_log(request: Request, call_next):
    started, request_id = time.perf_counter(), uuid.uuid4().hex[:12]
    error_type = None
    try:
        response = await call_next(request)
    except Exception as exc:  # never log the message: database errors can quote row values
        error_type = type(exc).__name__
        response = JSONResponse({"detail": "Internal error", "request_id": request_id}, 500)
    route = request.scope.get("route")
    extra = {"request_id": request_id, "method": request.method, "status": response.status_code,
             "route": getattr(route, "path", "unmatched"),  # the template, never the real path
             "duration_ms": round((time.perf_counter() - started) * 1000, 1),
             "tenant_id": getattr(request.state, "tenant_id", None)}
    if error_type:
        extra["error_type"] = error_type
    logs.log.info("request", extra=extra)
    response.headers["X-Request-ID"] = request_id
    response.headers["Cache-Control"] = "no-store"
    return response


@app.exception_handler(RequestValidationError)
async def invalid_request(request: Request, exc: RequestValidationError):
    # The default reply echoes the input, which may hold PHI.
    return JSONResponse({"detail": [{"loc": e["loc"], "type": e["type"]} for e in exc.errors()]}, 422)


@app.get("/health", tags=["Health"], summary="Is the service up")
def health():
    return {"status": "ok"}


@app.get("/ready", tags=["Health"], summary="Can it reach the database")
def ready():
    if db.ping():
        return {"status": "ready"}
    return JSONResponse({"status": "database unavailable"}, status_code=503)


# The built screen, if present. Mounted last so API routes win.
UI_DIR = Path(__file__).resolve().parent.parent / "ui" / "out"
if UI_DIR.is_dir():
    app.mount("/", StaticFiles(directory=UI_DIR, html=True), name="ui")
