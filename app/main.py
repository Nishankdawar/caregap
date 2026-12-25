from fastapi import FastAPI
from fastapi.responses import JSONResponse

from app import db, logs

logs.setup()
app = FastAPI(title="caregap")


@app.get("/health")
def health():
    return {"status": "ok"}


@app.get("/ready")
def ready():
    if db.ping():
        return {"status": "ready"}
    return JSONResponse({"status": "database unavailable"}, status_code=503)
