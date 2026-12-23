"""What the agent has to beat: one prompt with the evidence pasted in, and no tools."""

import json

from evidence_server.store import CaseStore

PROBLEM_LINES = 150
OTHER_LINES = 50


def everything_at_once(store: CaseStore) -> str:
    """All alerts, deploys and metrics, plus as many log lines as a person might paste.

    The baseline gets a fair chance: warnings and errors come first, since those are the lines
    most likely to matter, then other lines spread evenly over the whole case.
    """
    problems = [line for line in store.logs if line["level"] != "info"]
    others = [line for line in store.logs if line["level"] == "info"]
    chosen = [*evenly(problems, PROBLEM_LINES), *evenly(others, OTHER_LINES)]
    metrics = [json.dumps({"ref": f"metric:{service}:{name}:{number}", **point})
               for service, series in store.metrics.items()
               for name, points in series.items()
               for number, point in enumerate(points, 1)]
    parts = {
        "Services": [json.dumps(store.services)],
        "Alerts": [json.dumps(alert) for alert in store.alerts],
        "Deploys": [json.dumps(deploy) for deploy in store.deploys],
        "Metrics, highest or average value per 5 seconds": metrics,
        f"Logs: {len(chosen)} of {len(store.logs)} lines":
            [json.dumps(line) for line in sorted(chosen, key=lambda line: line["time"])],
    }
    return "\n\n".join(f"## {title}\n" + ("\n".join(lines) or "none") for title, lines in parts.items())


def evenly(items: list, count: int) -> list:
    if len(items) <= count:
        return items
    return [items[i * len(items) // count] for i in range(count)]
