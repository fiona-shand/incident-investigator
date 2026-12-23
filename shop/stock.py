"""Stock service: owns products, how many are left, and past orders.

The settings below exist so the lab can break it. Defaults are healthy.
"""

import os
import time
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import HTTPException, Request
from psycopg.rows import dict_row
from psycopg_pool import AsyncConnectionPool
from pydantic import BaseModel, Field

from shop.common import create_app

POOL_SIZE = int(os.environ.get("DB_POOL_SIZE", "10"))
WORK_SECONDS = int(os.environ.get("DB_WORK_MS", "0")) / 1000  # makes each query cost something
LEAK_KB = int(os.environ.get("LEAK_KB", "0"))
HISTORY_INDEX = os.environ.get("HISTORY_INDEX", "on") == "on"
SLOW_MS = 50

leaked: list[bytes] = []
pool = AsyncConnectionPool(
    os.environ.get("DATABASE_URL", "postgresql://shop:shop@127.0.0.1:5432/shop"),
    min_size=1, max_size=POOL_SIZE, timeout=1, open=False, kwargs={"row_factory": dict_row})


@asynccontextmanager
async def lifespan(_app):
    await pool.open(wait=True, timeout=30)
    async with pool.connection() as db:
        await db.execute("SELECT pg_advisory_lock(1)")
        for statement in Path(__file__).with_name("schema.sql").read_text().split(";"):
            if statement.strip():
                await db.execute(statement)
        await db.execute("CREATE INDEX IF NOT EXISTS past_orders_customer ON past_orders (customer_id)"
                         if HISTORY_INDEX else "DROP INDEX IF EXISTS past_orders_customer")
        await db.execute("ANALYZE past_orders")  # without statistics Postgres picks a slow plan
        await db.execute("SELECT pg_advisory_unlock(1)")
    yield
    await pool.close()


def connections_in_use() -> int:
    stats = pool.get_stats()
    return stats.get("pool_size", 0) - stats.get("pool_available", 0)


app, log = create_app("stock", lifespan, {
    "db_connections_in_use": connections_in_use,
    "db_connections_limit": lambda: POOL_SIZE,
})


async def run(request: Request, name: str, sql: str, values: tuple = ()) -> list[dict]:
    """Run one query, and log it if it was slow."""
    if LEAK_KB:
        leaked.append(os.urandom(LEAK_KB * 1024))
    async with pool.connection() as db:
        if WORK_SECONDS:
            await db.execute("SELECT pg_sleep(%s)", (WORK_SECONDS,))
        started = time.perf_counter()
        rows = await (await db.execute(sql, values)).fetchall()
        took = round((time.perf_counter() - started) * 1000, 1)
    if took > SLOW_MS:
        log.write("warning", "slow query", request.state.request_id, query=name, duration_ms=took)
    return rows


class Change(BaseModel):
    product_id: int
    quantity: int = Field(ge=1, le=10)


@app.get("/products")
async def products(request: Request):
    return await run(request, "list_products", "SELECT * FROM products ORDER BY id")


@app.get("/history/{customer_id}")
async def history(customer_id: int, request: Request):
    return await run(request, "order_history",
                     "SELECT product_id, count(*) AS orders, max(id) AS latest FROM past_orders"
                     " WHERE customer_id = %s GROUP BY product_id",
                     (customer_id,))


@app.post("/reserve")
async def reserve(change: Change, request: Request):
    rows = await run(
        request, "reserve_stock",
        "UPDATE products SET stock = stock - %s WHERE id = %s AND stock >= %s RETURNING price_cents",
        (change.quantity, change.product_id, change.quantity))
    if not rows:
        log.write("info", "not enough stock", request.state.request_id, product_id=change.product_id)
        raise HTTPException(409, "not enough stock")
    return rows[0]


@app.post("/release")
async def release(change: Change, request: Request):
    await run(request, "release_stock", "UPDATE products SET stock = stock + %s WHERE id = %s RETURNING id",
              (change.quantity, change.product_id))
    return {"released": change.quantity}
