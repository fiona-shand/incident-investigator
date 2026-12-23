"""Steady, slightly messy customer traffic: some declined cards, some sold-out products."""

import asyncio
import random

import httpx


class Customers:
    def __init__(self, url: str, per_second: float, note: str | None = None, seed: int = 7):
        self.url = url
        self.per_second = per_second
        self.note = note
        self.sent = 0
        self._chance = random.Random(seed)
        self._stopped = False

    def stop(self) -> None:
        self._stopped = True

    def _next_request(self) -> tuple[str, str, dict | None]:
        pick = self._chance.random()
        if pick < 0.3:
            return "GET", "/products", None
        if pick < 0.5:
            return "GET", f"/account/{self._chance.randrange(100_000)}/orders", None
        order = {
            "product_id": self._chance.choices([1, 2, 3, 4, 5], [30, 30, 20, 16, 4])[0],
            "quantity": self._chance.choice([1, 1, 1, 2, 3]),
            "card": "card_declined" if self._chance.random() < 0.03 else "card_ok"}
        if self.note and self._chance.random() < 0.1:
            order["note"] = self.note
        return "POST", "/orders", order

    async def shop(self) -> None:
        tasks: set[asyncio.Task] = set()
        limits = httpx.Limits(max_connections=None)
        async with httpx.AsyncClient(base_url=self.url, timeout=15, limits=limits) as client:
            async def send(method, path, body):
                try:
                    await client.request(method, path, json=body)
                except httpx.HTTPError:
                    pass  # a customer whose request failed; the services log what they saw

            while not self._stopped:
                task = asyncio.create_task(send(*self._next_request()))
                tasks.add(task)
                task.add_done_callback(tasks.discard)
                self.sent += 1
                await asyncio.sleep(self._chance.expovariate(self.per_second))
            await asyncio.gather(*tasks)
