"""Shared by all three services: structured JSON logs and a request ID on every call."""

import json
import os
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

REQUEST_ID = "x-request-id"


class Log:
    def __init__(self, service: str):
        self.service = service
        folder = Path(os.environ.get("LOG_DIR", "runtime/logs"))
        folder.mkdir(parents=True, exist_ok=True)
        self._file = open(folder / f"{service}.jsonl", "a", buffering=1)

    def write(self, level: str, message: str, request_id: str | None = None, **fields) -> None:
        now = datetime.now(timezone.utc).isoformat(timespec="milliseconds")
        line = {"time": now, "service": self.service, "level": level,
                "request_id": request_id, "message": message, **fields}
        self._file.write(json.dumps(line) + "\n")


def create_app(service: str, lifespan=None) -> tuple[FastAPI, Log]:
    app = FastAPI(title=service, lifespan=lifespan)
    log = Log(service)
    version = os.environ.get("SERVICE_VERSION", "dev")
    log.write("info", "service started", version=version)

    @app.middleware("http")
    async def record_request(request: Request, call_next):
        request_id = request.headers.get(REQUEST_ID) or uuid.uuid4().hex[:12]
        request.state.request_id = request_id
        started = time.perf_counter()
        try:
            response = await call_next(request)
        except Exception as error:  # log the failure instead of losing it
            log.write("error", "unhandled error", request_id, error=type(error).__name__)
            response = JSONResponse({"error": "internal error"}, status_code=500)
        if request.url.path != "/health":
            log.write("info", "request finished", request_id, method=request.method,
                      path=request.url.path, status=response.status_code,
                      duration_ms=round((time.perf_counter() - started) * 1000, 1))
        response.headers[REQUEST_ID] = request_id
        return response

    @app.get("/health")
    async def health():
        return {"service": service, "version": version}

    return app, log
