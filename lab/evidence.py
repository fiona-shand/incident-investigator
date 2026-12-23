"""Turn raw service logs into what an engineer would have: metrics and alerts."""

import json
import math
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path

BUCKET_SECONDS = 5
ALERT_RATE = 0.10
ALERT_BUCKETS = 2

SERVICE_MAP = {
    "web": {"description": "Customer-facing shop and checkout", "calls": ["stock", "payments"]},
    "payments": {"description": "Charges cards", "calls": []},
    "stock": {"description": "Products and stock levels", "calls": ["database"]},
    "database": {"description": "Postgres", "calls": []},
}


def iso(seconds: float) -> str:
    return datetime.fromtimestamp(seconds, timezone.utc).isoformat(timespec="milliseconds")


def seconds(time: str) -> float:
    return datetime.fromisoformat(time).timestamp()


def read_logs(folder: Path, start: float, end: float) -> dict[str, list[dict]]:
    logs = {}
    for path in sorted(folder.glob("*.jsonl")):
        lines = [json.loads(line) for line in path.read_text().splitlines()]
        logs[path.stem] = [line for line in lines if start <= seconds(line["time"]) < end]
    return logs


def build_metrics(logs: dict[str, list[dict]], start: float, end: float) -> dict:
    """Per service and 5-second bucket. Failures (5xx) and rejections (4xx) stay separate,
    because a service can break its callers without ever returning a 5xx itself."""
    first = math.ceil(start / BUCKET_SECONDS) * BUCKET_SECONDS
    buckets = range(first, int(end) - BUCKET_SECONDS + 1, BUCKET_SECONDS)
    metrics = {}
    for service, lines in logs.items():
        grouped = defaultdict(list)
        for line in lines:
            if line["message"] == "request finished":
                grouped[int(seconds(line["time"]) // BUCKET_SECONDS * BUCKET_SECONDS)].append(line)
        series = defaultdict(list)
        for bucket in buckets:
            requests = grouped[bucket]
            count = len(requests)
            durations = sorted(r["duration_ms"] for r in requests)
            values = {
                "request_count": count,
                "failure_rate": sum(r["status"] >= 500 for r in requests) / count if count else 0,
                "rejection_rate": sum(400 <= r["status"] < 500 for r in requests) / count if count else 0,
                "p95_ms": durations[math.ceil(0.95 * count) - 1] if count else None,
            }
            for name, value in values.items():
                series[name].append({"time": iso(bucket),
                                     "value": round(value, 3) if value is not None else None})
        metrics[service] = dict(series)
    return metrics


def build_alerts(metrics: dict) -> list[dict]:
    alerts = []
    for service, series in metrics.items():
        streak = 0
        for point in series["failure_rate"]:
            streak = streak + 1 if point["value"] > ALERT_RATE else 0
            if streak == ALERT_BUCKETS:
                alerts.append({"time": iso(seconds(point["time"]) + BUCKET_SECONDS), "service": service,
                               "title": f"{service}: more than {ALERT_RATE:.0%} of requests are failing",
                               "value": point["value"]})
                break
    return sorted(alerts, key=lambda alert: alert["time"])


def save_case(folder: Path, logs: dict, deploys: list[dict], start: float, end: float) -> None:
    metrics = build_metrics(logs, start, end)
    (folder / "logs").mkdir(parents=True, exist_ok=True)
    for service, lines in logs.items():
        text = "".join(json.dumps(line) + "\n" for line in lines)
        (folder / "logs" / f"{service}.jsonl").write_text(text)
    files = {
        "case.json": {"id": folder.name, "start": iso(start), "end": iso(end)},
        "metrics.json": metrics,
        "alerts.json": build_alerts(metrics),
        "deploys.json": deploys,
        "service_map.json": SERVICE_MAP,
    }
    for name, content in files.items():
        (folder / name).write_text(json.dumps(content, indent=1) + "\n")
