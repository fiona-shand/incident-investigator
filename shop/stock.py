"""Stock service: owns products and how many are left."""

import os
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import HTTPException, Request
from psycopg.rows import dict_row
from psycopg_pool import AsyncConnectionPool
from pydantic import BaseModel, Field

from shop.common import create_app

pool = AsyncConnectionPool(
    os.environ.get("DATABASE_URL", "postgresql://shop:shop@127.0.0.1:5432/shop"),
    min_size=1, max_size=10, open=False, kwargs={"row_factory": dict_row})


@asynccontextmanager
async def lifespan(_app):
    await pool.open(wait=True)
    async with pool.connection() as db:
        for statement in Path(__file__).with_name("schema.sql").read_text().split(";"):
            if statement.strip():
                await db.execute(statement)
    yield
    await pool.close()


app, log = create_app("stock", lifespan)


class Change(BaseModel):
    product_id: int
    quantity: int = Field(ge=1, le=10)


@app.get("/products")
async def products():
    async with pool.connection() as db:
        rows = await db.execute("SELECT * FROM products ORDER BY id")
        return await rows.fetchall()


@app.post("/reserve")
async def reserve(change: Change, request: Request):
    async with pool.connection() as db:
        rows = await db.execute(
            "UPDATE products SET stock = stock - %s WHERE id = %s AND stock >= %s RETURNING price_cents",
            (change.quantity, change.product_id, change.quantity))
        product = await rows.fetchone()
    if product is None:
        log.write("info", "not enough stock", request.state.request_id, product_id=change.product_id)
        raise HTTPException(409, "not enough stock")
    return product


@app.post("/release")
async def release(change: Change):
    async with pool.connection() as db:
        await db.execute("UPDATE products SET stock = stock + %s WHERE id = %s",
                         (change.quantity, change.product_id))
    return {"released": change.quantity}
