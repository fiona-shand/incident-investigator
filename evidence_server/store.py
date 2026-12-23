"""Reads one saved case. Knows nothing about answers, and never writes."""

import json
from datetime import datetime
from pathlib import Path

LEVELS = ("info", "warning", "error")


class BadRequest(ValueError):
    """A mistake the agent can fix: the message says what is allowed."""


def parse_time(value: str | None, name: str) -> datetime | None:
    if value is None:
        return None
    try:
        time = datetime.fromisoformat(value)
    except ValueError:
        time = None
    if time is None or time.tzinfo is None:
        raise BadRequest(f"{name} must be a full time with a zone, like 2026-01-31T10:15:00+00:00")
    return time


def page(items: list[dict], limit: int, maximum: int) -> dict:
    if not 1 <= limit <= maximum:
        raise BadRequest(f"limit must be between 1 and {maximum}")
    result = {"returned": min(len(items), limit), "total": len(items),
              "truncated": len(items) > limit, "results": items[:limit]}
    if result["truncated"]:
        result["note"] = f"Showing the first {limit} of {len(items)}. Narrow the filters to see the rest."
    return result


class CaseStore:
    def __init__(self, folder: Path):
        self.folder = Path(folder)
        if not (self.folder / "case.json").is_file():
            raise FileNotFoundError(f"no case at {self.folder}")
        self.info = self._load("case.json")
        self.services = self._load("service_map.json")
        self.metrics = self._load("metrics.json")
        self.alerts = [{"ref": f"alert:{n}", **alert} for n, alert in enumerate(self._load("alerts.json"), 1)]
        self.deploys = [{"ref": f"deploy:{n}", **d} for n, d in enumerate(self._load("deploys.json"), 1)]
        self.logs = []
        for path in sorted((self.folder / "logs").glob("*.jsonl")):
            for number, line in enumerate(path.read_text().splitlines(), 1):
                self.logs.append({"ref": f"log:{path.stem}:{number}", **json.loads(line)})
        self.logs.sort(key=lambda line: line["time"])

    def _load(self, name: str):
        return json.loads((self.folder / name).read_text())

    def _check_service(self, service: str | None) -> None:
        if service is not None and service not in self.services:
            raise BadRequest(f"unknown service '{service}'. Use one of: {', '.join(self.services)}")

    @staticmethod
    def _window(start: str | None, end: str | None):
        first, last = parse_time(start, "start"), parse_time(end, "end")
        if first and last and first >= last:
            raise BadRequest("start must be before end")
        return lambda time: ((first is None or datetime.fromisoformat(time) >= first)
                             and (last is None or datetime.fromisoformat(time) < last))

    def list_alerts(self) -> dict:
        return {"case": self.info, **page(self.alerts, 50, 50)}

    def list_deploys(self) -> dict:
        return page(self.deploys, 50, 50)

    def get_service_map(self) -> dict:
        return {"services": {name: {**about, "metrics": list(self.metrics.get(name, {}))}
                             for name, about in self.services.items()}}

    def search_logs(self, service=None, level=None, contains=None, request_id=None,
                    start=None, end=None, limit=30) -> dict:
        self._check_service(service)
        if level is not None and level not in LEVELS:
            raise BadRequest(f"unknown level '{level}'. Use one of: {', '.join(LEVELS)}")
        in_window = self._window(start, end)
        text = contains.lower() if contains else None
        return page([line for line in self.logs
                     if (service is None or line["service"] == service)
                     and (level is None or line["level"] == level)
                     and (request_id is None or line["request_id"] == request_id)
                     and (text is None or text in json.dumps(line).lower())
                     and in_window(line["time"])], limit, 100)

    def get_metrics(self, service: str, metric: str, start=None, end=None) -> dict:
        self._check_service(service)
        if service not in self.metrics:
            raise BadRequest(f"no metrics were recorded for '{service}'")
        if metric not in self.metrics[service]:
            raise BadRequest(f"'{service}' has no metric '{metric}'. Use one of: {', '.join(self.metrics[service])}")
        in_window = self._window(start, end)
        points = [{"ref": f"metric:{service}:{metric}:{number}", **point}
                  for number, point in enumerate(self.metrics[service][metric], 1)]
        return {"service": service, "metric": metric,
                **page([point for point in points if in_window(point["time"])], 200, 200)}

    def refs(self) -> set[str]:
        """Every piece of evidence that exists, used to catch invented citations."""
        found = {item["ref"] for item in [*self.alerts, *self.deploys, *self.logs]}
        for service, series in self.metrics.items():
            for metric, points in series.items():
                found.update(f"metric:{service}:{metric}:{n}" for n in range(1, len(points) + 1))
        return found
