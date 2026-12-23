"""The report format, and the check that every citation is real."""

from enum import StrEnum
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class Category(StrEnum):
    """Fixed choices, so code can score an answer without an AI judge."""

    BAD_DEPLOY = "bad_deploy"
    CONFIG_LIMIT = "config_limit"
    MISSING_INDEX = "missing_index"
    EXPIRED_CREDENTIAL = "expired_credential"
    EXTERNAL_PROVIDER = "external_provider"
    MEMORY_LEAK = "memory_leak"
    RETRY_STORM = "retry_storm"
    DISK_FULL = "disk_full"
    TRAFFIC_SPIKE = "traffic_spike"
    OTHER = "other"
    NONE = "none"


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Evidence(Strict):
    ref: str = Field(description="Exact ref returned by a tool, such as log:web:12 or deploy:1")
    shows: str = Field(description="What this item shows, in one sentence")


class RuledOut(Strict):
    cause: str
    why: str


class Report(Strict):
    """Lists come first and long text last: light models can garble whatever follows a long text field.
    It also means the evidence is written down before the verdict."""

    evidence: list[Evidence]
    ruled_out: list[RuledOut]
    status: Literal["cause_found", "no_fault", "not_enough_evidence"]
    category: Category = Field(description=(
        "The kind of root cause. Name what went wrong, not what triggered it: if a deploy led to a full "
        "disk, use disk_full. Use bad_deploy only when no other choice fits. Use 'none' unless status "
        "is cause_found"))
    service: str | None = Field(description="Service where the cause is, or null if status is not cause_found")
    confidence: Literal["low", "medium", "high"]
    next_step: str = Field(description="The one thing a person should do or check next, in one short sentence")
    cause: str = Field(description="What happened and why, in one to three sentences")


def citation_problems(report: Report, existing: set[str], seen: set[str]) -> list[str]:
    problems = []
    if report.status == "cause_found" and not report.evidence:
        problems.append("names a cause but cites no evidence")
    for item in report.evidence:
        if item.ref not in existing:
            problems.append(f"{item.ref} does not exist")
        elif item.ref not in seen:
            problems.append(f"{item.ref} was never read by the agent")
    return problems
