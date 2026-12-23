"""CardNet: a pretend outside card provider.

It is someone else's system, so its logs never go into a case. The lab changes how it behaves
through /control.
"""

import asyncio
import random

from fastapi import Request
from fastapi.responses import JSONResponse

from shop.common import create_app

app, log = create_app("cardnet")
DECLINED_CARD = "card_declined"
mode = "ok"


@app.post("/control")
async def control(request: Request):
    global mode
    mode = (await request.json())["mode"]
    return {"mode": mode}


@app.post("/v1/charges")
async def charge(request: Request):
    body = await request.json()
    if mode == "expired_key":
        return JSONResponse({"error": "unauthorized"}, status_code=401)
    if mode == "error":
        return JSONResponse({"error": "internal"}, status_code=500)
    await asyncio.sleep(random.uniform(1.0, 4.0) if mode == "slow" else random.uniform(0.02, 0.06))
    if body["card"] == DECLINED_CARD:
        return JSONResponse({"error": "card_declined"}, status_code=402)
    return {"status": "succeeded"}
