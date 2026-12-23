"""How each case breaks the shop, and its right answer.

The recorder writes the answer to answers/, never into the case folder.
Deploy summaries describe a change the way an engineer would. They never say what broke.
"""

from dataclasses import dataclass


@dataclass(frozen=True)
class Deploy:
    service: str
    old: str
    new: str
    summary: str


@dataclass(frozen=True)
class Fault:
    harmless: Deploy  # goes out while the shop is healthy, as a red herring
    breaking: Deploy
    answer: dict


FAULTS = {
    "case-01": Fault(
        harmless=Deploy("stock", "2.3.0", "2.3.1", "Update base image and dependencies"),
        breaking=Deploy("payments", "1.4.1", "1.5.0", "Align money fields with the shared style guide"),
        answer={
            "status": "cause_found",
            "category": "bad_deploy",
            "service": "payments",
            "explanation": "Payments 1.5.0 requires amount_minor, but web still sends amount_cents, "
                           "so payments rejects every charge and checkout fails.",
        },
    ),
}
