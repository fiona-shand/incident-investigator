"""Payments service: a stand-in for a card processor.

Version 1.5.0 renames the amount field. Web still sends the old name, so deploying
1.5.0 on its own breaks checkout. That is the fault behind case-01.
"""

import os

from fastapi import Request
from fastapi.responses import JSONResponse

from shop.common import create_app

app, log = create_app("payments")
VERSION = tuple(int(part) for part in os.environ.get("SERVICE_VERSION", "1.4.1").split("."))
AMOUNT_FIELD = "amount_minor" if VERSION >= (1, 5, 0) else "amount_cents"
DECLINED_CARD = "card_declined"


@app.post("/charge")
async def charge(request: Request):
    body = await request.json()
    request_id = request.state.request_id
    amount = body.get(AMOUNT_FIELD)
    if not isinstance(amount, int) or amount <= 0:
        log.write("warning", f"charge rejected: field '{AMOUNT_FIELD}' is required", request_id,
                  received_fields=sorted(body))
        return JSONResponse({"error": "invalid_request"}, status_code=422)
    if body.get("card") == DECLINED_CARD:
        log.write("info", "card declined", request_id)
        return JSONResponse({"error": "card_declined"}, status_code=402)
    log.write("info", "charge accepted", request_id, amount=amount)
    return {"status": "paid"}
