"""Shared by every service: JSON logs, a request ID on every call, and once-a-second samples."""

import json
import os
import threading
import time
import uuid
from collections.abc import Callable
from datetime import datetime, timezone
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

REQUEST_ID = "x-request-id"
VERSIONS = {"web": "3.1.0", "payments": "1.4.1", "stock": "2.3.0", "cardnet": "1.0.0"}


def now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds")


def memory_mb() -> float | None:
    try:
        status = Path("/proc/self/status").read_text()
    except OSError:  # not Linux
        return None
    return round(int(status.split("VmRSS:")[1].split()[0]) / 1024, 1)


class Log:
    def __init__(self, service: str, gauges: dict[str, Callable[[], float | None]]):
        self.service = service
        folder = Path(os.environ.get("LOG_DIR", "runtime/logs"))
        (folder / "samples").mkdir(parents=True, exist_ok=True)
        self._lines = open(folder / f"{service}.jsonl", "a", buffering=1)
        self._samples = open(folder / "samples" / f"{service}.jsonl", "a", buffering=1)
        self.gauges = {"memory_mb": memory_mb, **gauges}

    def write(self, level: str, message: str, request_id: str | None = None, **fields) -> None:
        line = {"time": now(), "service": self.service, "level": level,
                "request_id": request_id, "message": message, **fields}
        self._lines.write(json.dumps(line) + "\n")

    def sample_forever(self) -> None:
        limit = float(os.environ.get("MEMORY_LIMIT_MB", "0"))
        while True:
            values = {name: read() for name, read in self.gauges.items()}
            self._samples.write(json.dumps({"time": now(), **values}) + "\n")
            if limit and (values["memory_mb"] or 0) > limit:
                os._exit(137)  # what a container's memory limit does: no warning, no last words
            time.sleep(1)


def create_app(service: str, lifespan=None, gauges: dict | None = None) -> tuple[FastAPI, Log]:
    app = FastAPI(title=service, lifespan=lifespan)
    log = Log(service, gauges or {})
    version = os.environ.get("SERVICE_VERSION", VERSIONS[service])
    log.write("info", "service started", version=version)
    threading.Thread(target=log.sample_forever, daemon=True).start()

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
        if request.url.path not in ("/health", "/control"):
            log.write("info", "request finished", request_id, method=request.method,
                      path=request.url.path, status=response.status_code,
                      duration_ms=round((time.perf_counter() - started) * 1000, 1))
        response.headers[REQUEST_ID] = request_id
        return response

    @app.get("/health")
    async def health():
        return {"service": service, "version": version}

    return app, log
