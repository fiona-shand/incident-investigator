"""What the agent has to beat: one prompt with the evidence pasted in, and no tools.

It is meant to be the best single prompt a careful engineer would write, not an easy target. When
everything fits it gets everything. When it doesn't, it gets every alert and deploy, every metric
for the whole period in fewer points, and a count of every kind of log line with examples.
"""

import json

from evidence_server.store import CaseStore

PROBLEM_LINES = 150
OTHER_LINES = 50
SMALL_CASE = 10_000  # log lines
EXAMPLES = 2


def everything_at_once(store: CaseStore, counts: bool = True) -> str:
    small = len(store.logs) <= SMALL_CASE
    parts = {
        "Services": [json.dumps(store.services)],
        "Alerts": [json.dumps(alert) for alert in store.alerts],
        "Deploys": [json.dumps(deploy) for deploy in store.deploys],
        **(small_case(store) if small else large_case(store, counts)),
    }
    return "\n\n".join(f"## {title}\n" + ("\n".join(lines) or "none") for title, lines in parts.items())


def small_case(store: CaseStore) -> dict[str, list[str]]:
    """Every metric, and as many log lines as fit, warnings and errors first."""
    problems = [line for line in store.logs if line["level"] != "info"]
    others = [line for line in store.logs if line["level"] == "info"]
    chosen = sorted([*evenly(problems, PROBLEM_LINES), *evenly(others, OTHER_LINES)], key=lambda line: line["time"])
    return {
        "Metrics": [json.dumps({"ref": f"metric:{service}:{name}:{number}", **point})
                    for service, series in store.metrics.items() for name, points in series.items()
                    for number, point in enumerate(points, 1)],
        f"Logs: {len(chosen)} of {len(store.logs)} lines": [json.dumps(line) for line in chosen],
    }


def large_case(store: CaseStore, counts: bool) -> dict[str, list[str]]:
    metrics = []
    for service, series in store.metrics.items():
        for name, points in series.items():
            step = 10
            kept = [max(enumerate(points[i:i + step], i + 1), key=lambda item: item[1]["value"] or 0)
                    for i in range(0, len(points), step)]
            metrics.append(json.dumps([[f"metric:{service}:{name}:{number}", point["time"][11:16], point["value"]]
                                       for number, point in kept]))
    title = "Metrics: the highest value in every 10 minutes, as [ref, time, value]"
    if not counts:  # what you'd paste without a summary: errors and warnings spread over the period
        lines = evenly([line for line in store.logs if line["level"] != "info"], PROBLEM_LINES)
        return {title: metrics, f"{len(lines)} of the warnings and errors": [json.dumps(line) for line in lines]}
    problems = [group for level in ("error", "warning") for group in store.count_logs(level=level)["results"]]
    examples = []
    for group in problems:
        alike = [line for line in store.logs if line["service"] == group["service"]
                 and line["level"] == group["level"] and line["message"] == group["message"]]
        examples += [json.dumps(line) for line in evenly(alike, EXAMPLES)]
    return {
        title: metrics,
        "Every kind of warning and error, counted over 12 equal parts of the period":
            [json.dumps(group) for group in problems],
        "Examples of those lines": list(dict.fromkeys(examples)),
    }


def evenly(items: list, count: int) -> list:
    if len(items) <= count:
        return items
    return [items[i * len(items) // count] for i in range(count)]
