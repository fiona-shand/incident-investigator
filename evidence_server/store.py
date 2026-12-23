"""Reads one saved case. Knows nothing about answers, and never writes."""

import json
import math
from collections import Counter
from datetime import datetime
from pathlib import Path

LEVELS = ("info", "warning", "error")
MOST_POINTS = 24
MOST_GROUPS = 40
COMMON_FIELDS = {"ref", "time", "service", "level", "request_id", "message", "note"}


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
                    start=None, end=None, limit=15) -> dict:
        self._check_service(service)
        self._check_level(level)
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
        points = [(f"metric:{service}:{metric}:{number}", point["time"], point["value"])
                  for number, point in enumerate(self.metrics[service][metric], 1) if in_window(point["time"])]
        # Long ranges are shortened by keeping the highest point in each step, so a spike still shows.
        step = max(1, math.ceil(len(points) / MOST_POINTS))
        kept = [max(points[i:i + step], key=lambda point: point[2] or 0) for i in range(0, len(points), step)]
        result = {"service": service, "metric": metric, "columns": ["ref", "time", "value"],
                  "points": [[ref, time[:19], value] for ref, time, value in kept]}
        if step > 1:
            result["note"] = f"The highest of every {step} points. Give start and end to see every point."
        return result

    def count_logs(self, service=None, level=None, start=None, end=None) -> dict:
        """Group similar lines and count them over time: the quickest way to see what changed."""
        self._check_service(service)
        self._check_level(level)
        in_window = self._window(start, end)
        lines = [line for line in self.logs if (service is None or line["service"] == service)
                 and (level is None or line["level"] == level) and in_window(line["time"])]
        if not lines:
            return page([], MOST_GROUPS, MOST_GROUPS)
        first = datetime.fromisoformat(lines[0]["time"]).timestamp()
        width = max(1, (datetime.fromisoformat(lines[-1]["time"]).timestamp() - first) / 12)
        groups: dict[tuple, list[dict]] = {}
        for line in lines:
            groups.setdefault(self._kind(line), []).append(line)
        found = []
        for (name, severity, message, detail), members in groups.items():
            counts = Counter(min(11, int((datetime.fromisoformat(m["time"]).timestamp() - first) / width))
                             for m in members)
            found.append({"service": name, "level": severity, "message": message, **dict(detail),
                          "count": len(members), "over_time": [counts[i] for i in range(12)],
                          "first": {"ref": members[0]["ref"], "time": members[0]["time"]},
                          "last": {"ref": members[-1]["ref"], "time": members[-1]["time"]}})
        severity = {"error": 0, "warning": 1, "info": 2}
        found.sort(key=lambda group: (severity[group["level"]], -group["count"]))
        return {"over_time_covers": [lines[0]["time"], lines[-1]["time"]], **page(found[:MOST_GROUPS], MOST_GROUPS,
                                                                                  MOST_GROUPS)}

    @staticmethod
    def _kind(line: dict) -> tuple:
        """Lines are alike if they differ only in who, when and how long."""
        detail = tuple((key, value) for key, value in line.items()
                       if key not in COMMON_FIELDS and (isinstance(value, str) or key.endswith("status")))
        return line["service"], line["level"], line["message"], detail

    @staticmethod
    def _check_level(level: str | None) -> None:
        if level is not None and level not in LEVELS:
            raise BadRequest(f"unknown level '{level}'. Use one of: {', '.join(LEVELS)}")

    def refs(self) -> set[str]:
        """Every piece of evidence that exists, used to catch invented citations."""
        found = {item["ref"] for item in [*self.alerts, *self.deploys, *self.logs]}
        for service, series in self.metrics.items():
            for metric, points in series.items():
                found.update(f"metric:{service}:{metric}:{n}" for n in range(1, len(points) + 1))
        return found
