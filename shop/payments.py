"""Payments service: checks a charge, sends it to the outside card provider, saves a receipt.

The settings below exist so the lab can break it. Defaults are healthy.
"""

import errno
import os
import time
from contextlib import asynccontextmanager
from pathlib import Path

import httpx
from fastapi import Request
from fastapi.responses import JSONResponse

from shop.common import REQUEST_ID, create_app

CARDNET = os.environ.get("CARDNET_URL", "http://127.0.0.1:8003")
AMOUNT_FIELD = os.environ.get("AMOUNT_FIELD", "amount_cents")
DEBUG_LOG_KB = int(os.environ.get("DEBUG_LOG_KB", "0"))
DISK_BYTES = int(os.environ.get("DISK_LIMIT_MB", "500")) * 1024 * 1024
DATA = Path(os.environ.get("DATA_DIR", "runtime/data"))
RECEIPTS, DEBUG_LOG = DATA / "receipts.jsonl", DATA / "debug.log"
client: httpx.AsyncClient


@asynccontextmanager
async def lifespan(_app):
    global client
    DATA.mkdir(parents=True, exist_ok=True)
    async with httpx.AsyncClient(timeout=2.5) as client:
        yield


def size(path: Path) -> int:
    return path.stat().st_size if path.exists() else 0


def save(path: Path, text: str) -> None:
    """Write like a small disk would: whatever fits is written, then the write fails."""
    room = max(0, DISK_BYTES - size(RECEIPTS) - size(DEBUG_LOG))
    with open(path, "a") as file:
        file.write(text[:room])
    if len(text) > room:
        raise OSError(errno.ENOSPC, os.strerror(errno.ENOSPC))


app, log = create_app("payments", lifespan, {
    "disk_used_pct": lambda: round(100 * (size(RECEIPTS) + size(DEBUG_LOG)) / DISK_BYTES, 1),
    "debug_log_mb": lambda: round(size(DEBUG_LOG) / 1024 / 1024, 1),
})


@app.post("/charge")
async def charge(request: Request):
    body = await request.json()
    request_id = request.state.request_id
    amount = body.get(AMOUNT_FIELD)
    if not isinstance(amount, int) or amount <= 0:
        log.write("warning", f"charge rejected: field '{AMOUNT_FIELD}' is required", request_id,
                  received_fields=sorted(body))
        return JSONResponse({"error": "invalid_request"}, status_code=422)

    if DEBUG_LOG_KB:
        try:
            save(DEBUG_LOG, f"{request_id} " + "." * DEBUG_LOG_KB * 1024 + "\n")
        except OSError:
            pass  # losing a debug line must not stop a payment

    started = time.perf_counter()
    try:
        response = await client.post(f"{CARDNET}/v1/charges", headers={REQUEST_ID: request_id},
                                     json={"amount": amount, "card": body.get("card")})
    except httpx.HTTPError as error:
        log.write("error", "no answer from cardnet", request_id, error=type(error).__name__,
                  waited_ms=round((time.perf_counter() - started) * 1000))
        return JSONResponse({"error": "internal error"}, status_code=500)
    cardnet_ms = round((time.perf_counter() - started) * 1000)
    if response.status_code == 402:
        log.write("info", "card declined", request_id, cardnet_ms=cardnet_ms)
        return JSONResponse({"error": "card_declined"}, status_code=402)
    if response.status_code != 200:
        log.write("error", "cardnet refused the charge", request_id, cardnet_status=response.status_code,
                  cardnet_ms=cardnet_ms)
        return JSONResponse({"error": "internal error"}, status_code=500)
    try:
        save(RECEIPTS, f'{{"request_id": "{request_id}", "amount": {amount}}}\n')
    except OSError as error:
        log.write("error", "could not save receipt", request_id, error=error.strerror)
        return JSONResponse({"error": "internal error"}, status_code=500)
    log.write("info", "charge accepted", request_id, amount=amount, cardnet_ms=cardnet_ms)
    return {"status": "paid"}
