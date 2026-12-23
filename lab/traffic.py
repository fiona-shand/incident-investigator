"""Steady, slightly messy customer traffic: some declined cards, some sold-out products."""

import asyncio
import random

import httpx


async def send_traffic(url: str, stop: asyncio.Event, per_second: float = 8, seed: int = 7) -> int:
    chance = random.Random(seed)
    tasks: set[asyncio.Task] = set()
    sent = 0

    async with httpx.AsyncClient(base_url=url, timeout=10) as client:
        async def one():
            try:
                if chance.random() < 0.4:
                    await client.get("/products")
                else:
                    await client.post("/orders", json={
                        "product_id": chance.choices([1, 2, 3, 4, 5], [30, 30, 20, 16, 4])[0],
                        "quantity": chance.choice([1, 1, 1, 2, 3]),
                        "card": "card_declined" if chance.random() < 0.03 else "card_ok"})
            except httpx.HTTPError:
                pass  # a customer whose request failed; the services log what they saw

        while not stop.is_set():
            task = asyncio.create_task(one())
            tasks.add(task)
            task.add_done_callback(tasks.discard)
            sent += 1
            await asyncio.sleep(chance.expovariate(per_second))
        await asyncio.gather(*tasks)
    return sent
