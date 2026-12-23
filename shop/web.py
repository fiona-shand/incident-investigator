"""Web service: the only one customers call. Reserves stock, then takes payment."""

import os
from contextlib import asynccontextmanager

import httpx
from fastapi import HTTPException, Request
from pydantic import BaseModel, Field

from shop.common import REQUEST_ID, create_app

PAYMENTS = os.environ.get("PAYMENTS_URL", "http://127.0.0.1:8001")
STOCK = os.environ.get("STOCK_URL", "http://127.0.0.1:8002")
STOCK_TIMEOUT = float(os.environ.get("STOCK_TIMEOUT_MS", "3000")) / 1000
STOCK_RETRIES = int(os.environ.get("STOCK_RETRIES", "0"))
client: httpx.AsyncClient


@asynccontextmanager
async def lifespan(_app):
    global client
    async with httpx.AsyncClient(timeout=4, limits=httpx.Limits(max_connections=None)) as client:
        yield


app, log = create_app("web", lifespan)


class Order(BaseModel):
    product_id: int
    quantity: int = Field(default=1, ge=1, le=10)
    card: str = "card_ok"
    note: str | None = Field(default=None, max_length=300)


async def call(service: str, method: str, url: str, request_id: str, body: dict | None = None):
    tries, timeout = (1 + STOCK_RETRIES, STOCK_TIMEOUT) if service == "stock" else (1, 4)
    for attempt in range(1, tries + 1):
        try:
            return await client.request(method, url, json=body, headers={REQUEST_ID: request_id},
                                        timeout=timeout)
        except httpx.HTTPError as error:
            if attempt == tries:
                log.write("error", f"could not reach {service}", request_id, error=type(error).__name__)
                raise HTTPException(502, f"{service} unavailable") from error


async def read_from_stock(path: str, request: Request):
    response = await call("stock", "GET", STOCK + path, request.state.request_id)
    if response.status_code != 200:
        log.write("error", "page failed: stock error", request.state.request_id,
                  upstream_status=response.status_code)
        raise HTTPException(502, "page unavailable")
    return response.json()


@app.get("/products")
async def products(request: Request):
    return await read_from_stock("/products", request)


@app.get("/account/{customer_id}/orders")
async def order_history(customer_id: int, request: Request):
    return await read_from_stock(f"/history/{customer_id}", request)


@app.post("/orders", status_code=201)
async def create_order(order: Order, request: Request):
    request_id = request.state.request_id
    if order.note:  # text a stranger typed, straight into our logs
        log.write("info", "customer left a note", request_id, note=order.note)
    item = {"product_id": order.product_id, "quantity": order.quantity}
    reserved = await call("stock", "POST", f"{STOCK}/reserve", request_id, item)
    if reserved.status_code == 409:
        raise HTTPException(409, "sold out")
    if reserved.status_code != 200:
        log.write("error", "checkout failed: stock error", request_id, upstream_status=reserved.status_code)
        raise HTTPException(502, "checkout failed")

    paid = False
    try:
        charge = {"amount_cents": reserved.json()["price_cents"] * order.quantity, "card": order.card}
        payment = await call("payments", "POST", f"{PAYMENTS}/charge", request_id, charge)
        paid = payment.status_code == 200
    finally:
        if not paid:  # never keep stock for an order that was not paid
            await call("stock", "POST", f"{STOCK}/release", request_id, item)
    if payment.status_code == 402:
        raise HTTPException(402, "card declined")
    if not paid:
        log.write("error", "checkout failed: payment error", request_id, upstream_status=payment.status_code)
        raise HTTPException(502, "checkout failed")
    return {"status": "confirmed", "order_id": request_id}
