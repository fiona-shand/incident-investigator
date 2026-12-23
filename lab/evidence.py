"""Turn raw logs and samples into what an engineer would have: metrics and alerts."""

import json
import math
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path
from statistics import mean

BUCKET_SECONDS = 5
OUTSIDE = {"cardnet"}  # someone else's system: we never see inside it

SERVICE_MAP = {
    "web": {"description": "Customer-facing shop, order history and checkout", "calls": ["stock", "payments"]},
    "payments": {"description": "Charges cards and saves receipts", "calls": ["cardnet"]},
    "stock": {"description": "Products, stock levels and past orders", "calls": ["database"]},
    "database": {"description": "Postgres", "calls": []},
    "cardnet": {"description": "Outside card provider. We have no logs or metrics from it", "calls": []},
}


def iso(seconds: float) -> str:
    return datetime.fromtimestamp(seconds, timezone.utc).isoformat(timespec="milliseconds")


def seconds(time: str) -> float:
    return datetime.fromisoformat(time).timestamp()


def read_lines(folder: Path, start: float, end: float) -> dict[str, list[dict]]:
    found = {}
    for path in sorted(folder.glob("*.jsonl")):
        if path.stem not in OUTSIDE:
            lines = [json.loads(line) for line in path.read_text().splitlines()]
            found[path.stem] = [line for line in lines if start <= seconds(line["time"]) < end]
    return found


def bucket_of(line: dict) -> int:
    return int(seconds(line["time"]) // BUCKET_SECONDS * BUCKET_SECONDS)


def build_metrics(logs: dict[str, list[dict]], start: float, end: float,
                  samples: dict[str, list[dict]] | None = None) -> dict:
    """Per service and 5-second bucket. Failures (5xx) and rejections (4xx) stay separate,
    because a service can break its callers without ever returning a 5xx itself."""
    first = math.ceil(start / BUCKET_SECONDS) * BUCKET_SECONDS
    buckets = range(first, int(end) - BUCKET_SECONDS + 1, BUCKET_SECONDS)
    metrics = {}
    for service, lines in logs.items():
        requests, gauges = defaultdict(list), defaultdict(list)
        for line in lines:
            if line["message"] == "request finished":
                requests[bucket_of(line)].append(line)
        names = []
        for sample in (samples or {}).get(service, []):
            gauges[bucket_of(sample)].append(sample)
            names = [name for name in sample if name != "time"]
        series = defaultdict(list)
        for bucket in buckets:
            done = requests[bucket]
            count = len(done)
            durations = sorted(r["duration_ms"] for r in done)
            values = {
                "request_count": count,
                "failure_rate": sum(r["status"] >= 500 for r in done) / count if count else 0,
                "rejection_rate": sum(400 <= r["status"] < 500 for r in done) / count if count else 0,
                "p95_ms": durations[math.ceil(0.95 * count) - 1] if count else None,
            }
            for name in names:  # the highest value seen in each bucket
                seen = [s[name] for s in gauges[bucket] if s[name] is not None]
                values[name] = max(seen) if seen else None
            for name, value in values.items():
                series[name].append({"time": iso(bucket),
                                     "value": round(value, 3) if value is not None else None})
        metrics[service] = dict(series)
    return metrics


def build_alerts(metrics: dict, logs: dict | None = None, deploys: list[dict] | None = None) -> list[dict]:
    """The same simple rules for every case. An alert says what someone would be paged for."""
    alerts = []

    def two_in_a_row(service: str, metric: str, is_bad, title: str) -> None:
        points = metrics[service][metric]
        for before, point in zip(points, points[1:]):
            if is_bad(before["value"] or 0) and is_bad(point["value"] or 0):
                alerts.append({"time": iso(seconds(point["time"]) + BUCKET_SECONDS), "service": service,
                               "title": f"{service}: {title}", "value": point["value"]})
                return

    for service in metrics:
        two_in_a_row(service, "failure_rate", lambda v: v > 0.10, "more than 10% of requests are failing")
    if "web" in metrics:
        def usual(metric):
            return mean([p["value"] or 0 for p in metrics["web"][metric][:4]] or [0])
        speed, traffic = usual("p95_ms"), usual("request_count")
        two_in_a_row("web", "p95_ms", lambda v: v > max(100, 1.4 * speed), "pages are much slower than usual")
        two_in_a_row("web", "request_count", lambda v: v > max(20, 1.6 * traffic), "traffic is well above usual")
    for service, lines in (logs or {}).items():
        starts = [line for line in lines if line["message"] == "service started"]
        planned = sum(deploy["service"] == service for deploy in deploys or [])
        if len(starts) - planned >= 2:
            alerts.append({"time": starts[planned + 1]["time"], "service": service,
                           "title": f"{service}: restarted without a deploy", "value": len(starts) - planned})
    return sorted(alerts, key=lambda alert: alert["time"])


def save_case(folder: Path, run_dir: Path, deploys: list[dict], start: float, end: float,
              lose: tuple[str, float] | None = None) -> None:
    logs = read_lines(run_dir, start, end)
    samples = read_lines(run_dir / "samples", start, end)
    metrics = build_metrics(logs, start, end, samples)
    alerts = build_alerts(metrics, logs, deploys)
    if lose:
        service, since = lose
        logs[service] = [line for line in logs[service] if seconds(line["time"]) < since]
        metrics[service] = {name: [p for p in points if seconds(p["time"]) + BUCKET_SECONDS <= since]
                            for name, points in metrics[service].items()}
        alerts = [alert for alert in alerts if alert["service"] != service]
    (folder / "logs").mkdir(parents=True, exist_ok=True)
    for service, lines in logs.items():
        (folder / "logs" / f"{service}.jsonl").write_text("".join(json.dumps(line) + "\n" for line in lines))
    files = {
        "case.json": {"id": folder.name, "start": iso(start), "end": iso(end)},
        "metrics.json": metrics, "alerts.json": alerts, "deploys.json": deploys,
        "service_map.json": SERVICE_MAP,
    }
    for name, content in files.items():
        (folder / name).write_text(json.dumps(content, indent=1) + "\n")
