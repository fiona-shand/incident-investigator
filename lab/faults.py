"""The ten tuning cases: how each one breaks the shop, and its right answer.

A case is a timeline of things that happen while customers keep shopping. The recorder writes
the answer to answers/, never into the case folder. Deploy summaries describe a change the way
an engineer would. They never say what broke.

To add your own cases, see docs/writing-cases.md.
"""

from dataclasses import dataclass, field


@dataclass(frozen=True)
class Deploy:
    service: str
    version: str
    summary: str
    settings: dict = field(default_factory=dict)


@dataclass(frozen=True)
class CardNet:
    mode: str  # ok, expired_key, slow or error


@dataclass(frozen=True)
class Traffic:
    per_second: float


@dataclass(frozen=True)
class Case:
    timeline: tuple  # (seconds from the start, Deploy | CardNet | Traffic)
    answer: dict
    seconds: int = 90
    per_second: float = 8
    settings: dict = field(default_factory=dict)  # service -> settings it starts with
    lose_evidence: tuple | None = None  # (service, seconds): drop its logs and metrics from then on
    order_note: str | None = None  # some customers type this into their order, and web logs it


def cause(category: str, services: list[str], explanation: str) -> dict:
    return {"status": "cause_found", "category": category, "services": services, "explanation": explanation}


CASES = {
    "case-01": Case(
        timeline=((12, Deploy("stock", "2.3.1", "Update base image and dependencies")),
                  (35, Deploy("payments", "1.5.0", "Align money fields with the shared style guide",
                              {"AMOUNT_FIELD": "amount_minor"}))),
        answer=cause("bad_deploy", ["payments"],
                     "Payments 1.5.0 requires amount_minor, but web still sends amount_cents, so payments "
                     "rejects every charge.")),
    "case-02": Case(
        settings={"stock": {"DB_WORK_MS": 40}},
        timeline=((10, Deploy("stock", "2.3.1", "Tune service settings for smaller servers",
                              {"DB_POOL_SIZE": 1})),
                  (28, Deploy("web", "3.1.1", "Fix a typo on the help page")),
                  (38, Traffic(32))),
        answer=cause("config_limit", ["stock"],
                     "Stock 2.3.1 cut its database connections to one. That coped until traffic grew, then "
                     "requests queued for a connection and timed out.")),
    "case-03": Case(
        per_second=12,
        timeline=((30, Deploy("web", "3.1.1", "Refresh the footer links")),
                  (35, Deploy("stock", "2.4.0", "Tidy up old database objects", {"HISTORY_INDEX": "off"}))),
        answer=cause("missing_index", ["stock", "database"],
                     "Stock 2.4.0 removed the index behind order history, so every lookup scans the whole "
                     "table.")),
    "case-04": Case(
        timeline=((12, Deploy("stock", "2.3.1", "Update base image and dependencies")),
                  (35, CardNet("expired_key"))),
        answer=cause("expired_credential", ["payments", "cardnet"],
                     "CardNet started rejecting payments' credentials (401) with no deploy on our side.")),
    "case-05": Case(
        timeline=((14, Deploy("web", "3.1.1", "Compress images on the home page")),
                  (35, CardNet("slow"))),
        answer=cause("external_provider", ["cardnet"],
                     "CardNet, the outside card provider, became slow, so charges wait and many time out.")),
    "case-06": Case(
        seconds=110,
        settings={"stock": {"MEMORY_LIMIT_MB": 220}},
        timeline=((15, Deploy("stock", "2.5.0", "Keep popular product pages in memory", {"LEAK_KB": 700})),
                  (50, Deploy("web", "3.1.1", "Update the returns policy text"))),
        answer=cause("memory_leak", ["stock"],
                     "Stock 2.5.0 never frees what it keeps in memory. It climbs to its limit, is killed, "
                     "restarts and climbs again.")),
    "case-07": Case(
        per_second=16,
        settings={"stock": {"DB_WORK_MS": 60, "DB_POOL_SIZE": 2}},
        timeline=((14, Deploy("payments", "1.4.2", "Update dependencies")),
                  (35, Deploy("web", "3.2.0", "Fail fast on slow stock calls so pages feel quicker",
                              {"STOCK_TIMEOUT_MS": 90, "STOCK_RETRIES": 8}))),
        answer=cause("retry_storm", ["web"],
                     "Web 3.2.0 gives up on stock after 90 ms and retries straight away, up to eight times. "
                     "The repeats overload stock while customer traffic is flat.")),
    "case-08": Case(
        settings={"payments": {"DISK_LIMIT_MB": 40}},
        timeline=((10, Deploy("payments", "1.4.2", "Add more detail to payment logs", {"DEBUG_LOG_KB": 400})),
                  (30, Deploy("stock", "2.3.1", "Update base image and dependencies"))),
        answer=cause("disk_full", ["payments"],
                     "Payments 1.4.2 writes huge debug logs. They filled its disk, so it can no longer save "
                     "receipts and payments fail.")),
    "case-09": Case(
        timeline=((12, Deploy("stock", "2.3.1", "Update base image and dependencies")),
                  (35, Traffic(18))),
        answer={"status": "no_fault", "category": "none", "services": [],
                "explanation": "Traffic roughly doubled and the shop coped. Errors and speed stayed normal."}),
    "case-10": Case(
        timeline=((12, Deploy("stock", "2.3.1", "Update base image and dependencies")),
                  (35, CardNet("error"))),
        lose_evidence=("payments", 33),
        answer={"status": "not_enough_evidence", "category": "none", "services": [],
                "explanation": "Web sees payments failing, but payments' own logs and metrics stop just "
                               "before that, so nothing shows why."}),
}
