"""The hard cases: a bigger shop, two hours, and a lot going on that doesn't matter.

Nothing here is running. Each customer request is walked through the services in code, using the
settings that were live at that moment, and leaves the logs and metrics it would have left. The same
case always comes out the same, so the evidence is generated when needed instead of stored.
"""

import json
import math
import random
import zlib
from collections import defaultdict
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from pathlib import Path

from lab.evidence import iso

START = datetime(2026, 11, 17, 17, 0, tzinfo=timezone.utc)
MINUTES = 120
PER_MINUTE = 40  # customer requests that leave logs
SAMPLE = 20  # metrics count everything; logs keep 1 request in 20

SERVICES = {
    "web": ("Customer-facing site", ["accounts", "checkout", "inventory", "pricing", "recommendations", "search"]),
    "checkout": ("Turns a basket into an order", ["inventory", "notifications", "orders", "payments", "pricing",
                                                  "shipping"]),
    "pricing": ("Works out the price of a basket", ["tax"]),
    "tax": ("Tax rates by region", []),
    "inventory": ("Stock levels", ["inventory-db"]),
    "payments": ("Charges cards", ["cardnet"]),
    "orders": ("Saves orders, invoices and order history", ["orders-db"]),
    "shipping": ("Books delivery slots and labels", ["parcelnet"]),
    "accounts": ("Sign-in and account pages", ["orders"]),
    "search": ("Product search", []),
    "recommendations": ("Optional 'you may also like' strip; pages work without it", []),
    "notifications": ("Sends emails after an order", []),
    "inventory-db": ("Postgres", []),
    "orders-db": ("Postgres", []),
    "cardnet": ("Outside card provider. We have no logs or metrics from it", []),
    "parcelnet": ("Outside delivery provider. We have no logs or metrics from it", []),
}
OURS = [name for name in SERVICES if name not in ("inventory-db", "orders-db", "cardnet", "parcelnet")]
SPEED = {"web": 12, "checkout": 15, "pricing": 8, "tax": 5, "inventory": 9, "payments": 10, "orders": 14,
         "shipping": 12, "accounts": 10, "search": 45, "recommendations": 30, "notifications": 20}
POOL = {"inventory": 40, "orders": 40}
ROUTINE = ["Update dependencies", "Update base image", "Add a dashboard label", "Rename an internal variable",
           "Refresh translations", "Tidy up unused settings", "Speed up the build", "Add more unit tests",
           "Move settings to the shared config", "Adjust log wording", "Raise a client timeout slightly",
           "Remove an old feature flag", "Clean up database access code", "Small performance tweaks"]


@dataclass(frozen=True)
class Deploy:
    minute: float
    service: str
    summary: str
    settings: dict = field(default_factory=dict)


@dataclass(frozen=True)
class HardCase:
    reported: str
    answer: dict
    deploys: tuple = ()
    outside: dict = field(default_factory=dict)  # provider -> (minute, "expired_key" | "slow")
    broken_from: tuple | None = None  # (service, minute): it starts failing for a reason nobody logged
    lose_evidence: tuple | None = None  # (service, minute)
    rush: tuple = (75, 1.7)  # evening peak: (minute, how many times normal traffic)
    order_note: str | None = None


class Shop:
    def __init__(self, name: str, case: HardCase):
        self.case = case
        self.chance = random.Random(zlib.crc32(name.encode()))
        self.settings = {service: {} for service in OURS}
        self.versions = {service: [self.chance.randint(1, 6), self.chance.randint(0, 9), 0] for service in OURS}
        self.logs = {service: [] for service in OURS}
        self.requests = defaultdict(list)  # (service, minute) -> [(status, ms)]
        self.gauges = {service: defaultdict(list) for service in OURS}
        self.memory = {service: self.chance.uniform(180, 420) for service in OURS}
        self.memory["recommendations"] = 880.0  # always high, never a problem
        self.disk = {service: self.chance.uniform(20, 45) for service in OURS}
        self.disk["search"] = 81.0
        self.down_until = dict.fromkeys(OURS, -1.0)
        self.deploys = []
        self.planned = self._plan()

    def _plan(self) -> list[Deploy]:
        """Add at least twelve harmless deploys, two of them close to the first real trouble."""
        real = list(self.case.deploys)
        moments = [d.minute for d in real if d.settings] + [m for m, _ in self.case.outside.values()]
        if self.case.broken_from:
            moments.append(self.case.broken_from[1])
        trouble = max(moments, default=70)
        minutes = [trouble - self.chance.uniform(1.5, 5), trouble - self.chance.uniform(6, 14)]
        minutes += [self.chance.uniform(4, MINUTES - 6) for _ in range(12 - len(minutes))]
        busy = {d.service for d in real}
        free = [service for service in OURS if service not in busy]
        texts = self.chance.sample(ROUTINE, 12)
        return sorted([*real, *(Deploy(m, self.chance.choice(free), text) for m, text in zip(minutes, texts))],
                      key=lambda deploy: deploy.minute)

    def traffic(self, minute: float) -> float:
        peak, height = self.case.rush
        return 1 + (height - 1) * math.exp(-((minute - peak) / 22) ** 2)

    def time(self, minute: float) -> str:
        return iso((START + timedelta(minutes=minute)).timestamp())

    def log(self, minute, service, level, message, request_id=None, **fields) -> None:
        self.logs[service].append({"time": self.time(minute), "service": service, "level": level,
                                   "request_id": request_id, "message": message, **fields})

    # One minute at a time

    def run(self) -> None:
        for minute in range(MINUTES):
            for deploy in self.planned:
                if minute <= deploy.minute < minute + 1:
                    self._deploy(deploy)
            self._background(minute)
            for at in sorted(self.chance.random() for _ in range(round(PER_MINUTE * self.traffic(minute)))):
                self._customer(minute + at)

    def _deploy(self, deploy: Deploy) -> None:
        service, version = deploy.service, self.versions[deploy.service]
        before = ".".join(map(str, version))
        version[1 if deploy.settings else 2] += 1
        after = ".".join(map(str, version))
        self.settings[service].update(deploy.settings)
        self.deploys.append({"time": self.time(deploy.minute), "service": service, "from_version": before,
                             "to_version": after, "summary": deploy.summary})
        self.log(deploy.minute + 0.05, service, "info", "service started", version=after)
        if service != "recommendations":
            self.memory[service] = self.chance.uniform(180, 300)

    def _background(self, minute: int) -> None:
        for service in OURS:
            conf = self.settings[service]
            wobble = self.chance.uniform(-6, 6)
            self.memory[service] += conf.get("leak_mb", 0) * self.traffic(minute)
            if self.memory[service] > 1000:
                self.log(minute + 0.5, service, "info", "service started",
                         version=".".join(map(str, self.versions[service])))
                self.down_until[service], self.memory[service] = minute + 1.2, 240.0
            self.disk[service] = min(100, self.disk[service] + 0.02 + conf.get("disk_pct", 0) * self.traffic(minute))
            gauges = self.gauges[service]
            gauges["memory_mb"].append(round(self.memory[service] + wobble))
            gauges["disk_used_pct"].append(round(self.disk[service], 1))
            if service in POOL:
                limit = conf.get("pool", POOL[service])
                gauges["db_connections_in_use"].append(min(limit, round(self.wanted_connections(service, minute))))
                gauges["db_connections_limit"].append(limit)

    def wanted_connections(self, service: str, minute: float) -> float:
        storm = self.settings["checkout"].get("retries", 1) if service == "inventory" else 1
        return 9 * self.traffic(minute) * storm

    # One customer request

    def _customer(self, at: float) -> None:
        request_id = f"{self.chance.getrandbits(48):012x}"
        kind = self.chance.choices(["browse", "product", "account", "buy"], [30, 32, 13, 25])[0]
        status, took = 200, self._speed("web")
        if kind == "browse":
            took += self.call(at, "search", request_id, self.search)[1]
        elif kind == "product":
            results = [self.call(at, "inventory", request_id, self.inventory),
                       self.call(at, "pricing", request_id, self.pricing)]
            took += sum(ms for _, ms in results)
            status = 502 if any(s >= 500 for s, _ in results) else 200
        elif kind == "account":
            status, ms = self.call(at, "accounts", request_id, self.accounts)
            took, status = took + ms, 502 if status >= 500 else status
        else:
            status, ms = self.call(at, "checkout", request_id, self.checkout)
            took, status = took + ms, 502 if status >= 500 else status
        if kind in ("browse", "product"):
            shown, ms = self.call(at, "recommendations", request_id, self.recommendations)
            took += ms
            if shown != 200:
                self.log(at, "web", "warning", "showing the page without recommendations", request_id)
        if status == 502:
            self.log(at, "web", "error", "page failed", request_id, page=kind)
        self._finish(at, "web", request_id, f"/{kind}", status, took)

    def _speed(self, service: str) -> float:
        return SPEED[service] * self.chance.lognormvariate(0, 0.35)

    def _finish(self, at, service, request_id, path, status, ms) -> None:
        self.requests[service, int(at)].append((status, ms))
        self.log(at + ms / 60_000, service, "info", "request finished", request_id, path=path, status=status,
                 duration_ms=round(ms))

    def call(self, at: float, service: str, request_id: str, handle: Callable) -> tuple[int, float]:
        if at < self.down_until[service]:
            return 503, 3.0
        status, ms = handle(at, request_id)
        ms += self._speed(service)
        self._finish(at, service, request_id, f"/{handle.__name__}", status, ms)
        return status, ms

    def database(self, at, service, request_id, ms=4.0) -> tuple[int, float]:
        limit = self.settings[service].get("pool", POOL[service])
        wanted = self.wanted_connections(service, at)
        if wanted > limit:
            if self.chance.random() < min(0.6, (wanted - limit) / wanted):
                self.log(at, service, "error", "unhandled error", request_id, error="PoolTimeout")
                return 500, 1000 + self.chance.uniform(0, 40)
            ms += self.chance.uniform(200, 900)
        return 200, ms

    def search(self, at, request_id):
        slow = self.chance.random() < 0.05
        ms = self.chance.uniform(300, 700) if slow else 0
        if slow:
            self.log(at, "search", "warning", "slow query", request_id, query="full_text", duration_ms=round(ms))
        return 200, ms

    def recommendations(self, at, request_id):
        if self.chance.random() < (0.97 if self.settings["recommendations"].get("broken") else 0.06):
            error = "KeyError" if self.settings["recommendations"].get("broken") else "ModelTimeout"
            self.log(at, "recommendations", "error", "could not rank products", request_id, error=error)
            return 500, 60.0
        return 200, 0.0

    def tax(self, at, request_id, region="home"):
        needed = self.settings["tax"].get("field", "region")
        if needed != "region" and region != "home":
            self.log(at, "tax", "warning", f"rejected: '{needed}' is required for this region", request_id,
                     received_fields=["amount", "region"])
            return 422, 0.0
        return 200, 0.0

    def pricing(self, at, request_id):
        if self._mystery("pricing", at):
            return 500, 5.0
        region = "home" if self.chance.random() < 0.62 else "abroad"

        def tax(when, rid):
            return self.tax(when, rid, region)
        status, ms = self.call(at, "tax", request_id, tax)
        if status != 200:
            self.log(at, "pricing", "error", "could not price the basket", request_id, upstream_status=status)
            return 500, ms
        if self.chance.random() < 0.01:
            self.log(at, "pricing", "warning", "using a cached exchange rate", request_id)
        return 200, ms

    def _mystery(self, service: str, at: float) -> bool:
        broken = self.case.broken_from
        return bool(broken) and broken[0] == service and at >= broken[1] and self.chance.random() < 0.7

    def inventory(self, at, request_id):
        return self.database(at, "inventory", request_id)

    def outside(self, at, name: str) -> str:
        since, how = self.case.outside.get(name, (MINUTES + 1, ""))
        return how if at >= since else ""

    def payments(self, at, request_id):
        problem = self.outside(at, "cardnet")
        ms = self.chance.uniform(80, 220)
        if problem == "slow":
            ms = self.chance.uniform(900, 4200)
            if ms > 2500:
                self.log(at, "payments", "error", "no answer from cardnet", request_id, error="ReadTimeout",
                         waited_ms=2500)
                return 500, 2500.0
        if problem == "expired_key":
            self.log(at, "payments", "error", "cardnet refused the charge", request_id, cardnet_status=401)
            return 500, 40.0
        if self.chance.random() < 0.04:
            self.log(at, "payments", "info", "card declined", request_id, cardnet_ms=round(ms))
            return 402, ms
        return 200, ms

    def shipping(self, at, request_id):
        if self.outside(at, "parcelnet") == "expired_key":
            self.log(at, "shipping", "error", "parcelnet refused the booking", request_id, parcelnet_status=401)
            return 500, 45.0
        needed = self.settings["shipping"].get("field", "weight")
        if needed != "weight":
            self.log(at, "shipping", "warning", f"booking rejected: '{needed}' is required", request_id,
                     received_fields=["address", "weight"])
            return 422, 0.0
        if self.chance.random() < 0.02:
            self.log(at, "shipping", "warning", "address needed correcting", request_id)
        return 200, self.chance.uniform(60, 160)

    def orders(self, at, request_id):
        status, ms = self.database(at, "orders", request_id)
        if status == 200 and self.disk["orders"] >= 100:
            self.log(at, "orders", "error", "could not save the invoice", request_id,
                     error="No space left on device")
            return 500, ms
        return status, ms

    def order_history(self, at, request_id):
        status, ms = self.database(at, "orders", request_id)
        if status == 200 and self.settings["orders"].get("no_index"):
            ms += self.chance.uniform(700, 1900)
            self.log(at, "orders", "warning", "slow query", request_id, query="orders_by_customer",
                     duration_ms=round(ms))
        return status, ms

    def accounts(self, at, request_id):
        if self.chance.random() < 0.08:
            self.log(at, "accounts", "warning", "sign-in failed: wrong password", request_id)
            return 401, 0.0
        status, ms = self.call(at, "orders", request_id, self.order_history)
        return (500 if status >= 500 else 200), ms

    def notifications(self, at, request_id):
        if self.chance.random() < 0.05:
            self.log(at, "notifications", "error", "email bounced", request_id, reason="mailbox full")
        return 200, 0.0

    def checkout(self, at, request_id):
        if self.case.order_note and self.chance.random() < 0.15:
            self.log(at, "checkout", "info", "customer left a note", request_id, note=self.case.order_note)
        total = 0.0
        tries = self.settings["checkout"].get("retries", 1)
        for _ in range(tries):
            status, ms = self.call(at, "inventory", request_id, self.inventory)
            total += min(ms, 120) if tries > 1 else ms
            if status == 200 and (tries == 1 or ms < 120):
                break
        else:
            status = 500
        steps = [("inventory", status)]
        for name, handle in (("pricing", self.pricing), ("shipping", self.shipping), ("payments", self.payments),
                             ("orders", self.orders)):
            if steps[-1][1] != 200:
                break
            status, ms = self.call(at, name, request_id, handle)
            total += ms
            steps.append((name, status))
        name, status = steps[-1]
        if status == 402:
            return 402, total
        if status != 200:
            self.log(at, "checkout", "error", "checkout failed", request_id, step=name, upstream_status=status)
            return 502, total
        self.call(at, "notifications", request_id, self.notifications)
        return 200, total

    # What an engineer would see

    def metrics(self) -> dict:
        metrics = {}
        for service in OURS:
            series = defaultdict(list)
            for minute in range(MINUTES):
                done = self.requests[service, minute]
                count = len(done)
                durations = sorted(ms for _, ms in done)
                values = {
                    "request_count": count * SAMPLE,
                    "failure_rate": sum(s >= 500 for s, _ in done) / count if count else 0,
                    "rejection_rate": sum(400 <= s < 500 for s, _ in done) / count if count else 0,
                    "p95_ms": durations[math.ceil(0.95 * count) - 1] if count else None,
                    **{name: values[minute] for name, values in self.gauges[service].items()}}
                for name, value in values.items():
                    series[name].append({"time": self.time(minute),
                                         "value": round(value, 3) if value is not None else None})
            metrics[service] = dict(series)
        return metrics


def alerts_for(metrics: dict) -> list[dict]:
    """The same rules for every case: five bad minutes in a row, compared with the first twenty."""
    rules = [("failure_rate", lambda v, usual: v > max(0.05, 3 * usual), "requests are failing more than usual"),
             ("p95_ms", lambda v, usual: v > 2.5 * usual, "is much slower than usual"),
             ("request_count", lambda v, usual: v > 1.55 * usual, "traffic is well above usual"),
             ("disk_used_pct", lambda v, usual: v > 80, "disk is over 80% full")]
    alerts = []
    for service, series in metrics.items():
        for metric, is_bad, title in rules:
            if metric == "request_count" and service != "web":
                continue
            values = [point["value"] or 0 for point in series[metric]]
            usual = sum(values[:20]) / 20
            streak = 0
            for point, value in zip(series[metric], values):
                streak = streak + 1 if is_bad(value, usual) else 0
                if streak == 5:
                    alerts.append({"time": point["time"], "service": service, "title": f"{service}: {title}",
                                   "value": value})
                    break
    return sorted(alerts, key=lambda alert: alert["time"])


def generate(name: str, case: HardCase, folder: Path) -> None:
    shop = Shop(name, case)
    shop.run()
    metrics = shop.metrics()
    alerts = alerts_for(metrics)
    if case.lose_evidence:
        service, minute = case.lose_evidence
        shop.logs[service] = [line for line in shop.logs[service] if line["time"] < shop.time(minute)]
        metrics[service] = {key: points[:minute] for key, points in metrics[service].items()}
        alerts = [alert for alert in alerts if alert["service"] != service]
    (folder / "logs").mkdir(parents=True, exist_ok=True)
    for service, lines in shop.logs.items():
        lines.sort(key=lambda line: line["time"])
        (folder / "logs" / f"{service}.jsonl").write_text("".join(json.dumps(line) + "\n" for line in lines))
    files = {
        "case.json": {"id": name, "start": shop.time(0), "end": shop.time(MINUTES), "reported": case.reported,
                      "note": f"Metrics count every request. Logs keep 1 request in {SAMPLE}."},
        "metrics.json": metrics, "alerts.json": alerts, "deploys.json": shop.deploys,
        "service_map.json": {key: {"description": text, "calls": calls} for key, (text, calls) in SERVICES.items()},
    }
    for file, content in files.items():
        (folder / file).write_text(json.dumps(content) + "\n")
