# Incident investigator

An AI agent that works out why a small online shop broke, and shows its evidence.

I break the shop on purpose, save what an engineer would have seen (logs, metrics, alerts and
deploys), then ask the agent for the cause. It can only look: it has five read-only tools and
no way to change anything. Code then checks that every piece of evidence it cites is real.

> **Status: the eval is built but hasn't been run yet, so there is no accuracy score.** Ten tuning
> cases, a scorer and a baseline are ready. Results will go here, including the misses.

## Try it

You need Python 3.11+, Docker, and an [Anthropic API key](https://console.anthropic.com).

```bash
make setup
make test                      # free, no key needed
cp .env.example .env           # then add your key
make investigate CASE=case-01  # one case; stops at about $0.50
make eval                      # all ten, agent and baseline; stops at about $5
```

The cases are already saved in this repo, so Docker is only needed to run the shop (`make up`)
or record a case again (`make record`).

## How it works

```
fault script ──► demo shop ──► case folder ──► MCP server ──► agent ──► report
     │        web, payments,   logs, metrics,   5 read-only   Claude       │
     │        stock, Postgres  alerts, deploys  tools         Agent SDK    ▼
     └───────────────► answer key (the agent never sees it) ───────────► scorer
```

| Folder | What it does |
| --- | --- |
| `shop/` | The demo shop: three FastAPI services, Postgres and a pretend outside card provider |
| `lab/` | Sends traffic, breaks the shop and saves the evidence |
| `evidence_server/` | The MCP server. Works with any MCP client, not only this agent |
| `investigator/` | The agent, the baseline it has to beat, the report format and the citation check |
| `evals/` | Runs the cases and scores the reports |
| `.claude/skills/investigate/` | A Claude Code skill to run a case and review its report |
| `cases/`, `answers/` | Saved evidence, and the right answers kept apart from it |

## The cases

The failures are real: the recorder starts the services, sends customer traffic, and makes one thing
go wrong. In most cases the obvious suspect is innocent.

| Case | What the agent sees first | What makes it hard |
| --- | --- | --- |
| 1 | Web checkout fails | The guilty service reports no failures of its own |
| 2 | Everything slows as traffic grows | The real cause shipped half a minute earlier and looked harmless |
| 3 | Pages are slow | Two deploys land five seconds apart |
| 4 | Payments are refused | No deploy anywhere near it |
| 5 | Payments time out | The slow part is outside our systems |
| 6 | A service keeps restarting | It never logs why |
| 7 | One service is overloaded | Customer traffic is flat |
| 8 | Receipts can't be saved | The error isn't the root cause |
| 9 | A traffic alert fires | Nothing is wrong |
| 10 | Checkout fails | The logs that would explain it are missing |

The full answers are in `lab/faults.py` and `answers/`.

## Design decisions

- **Saved evidence, not a live system.** Every run sees exactly the same incident, so scores can
  be compared. The cost is that the agent can't run new checks.
- **Failures and rejections are separate metrics.** One "error rate" would hide the most useful
  clue in case 1.
- **Citations are checked by code.** Each one must exist and must have been read during that run.
  This catches invented evidence. It doesn't prove the reasoning is right, which is what evals are for.
- **Causes come from a fixed list**, so scoring needs no AI judge. The list also gives the agent a
  hint, which is a fair criticism of the score.
- **The baseline gets a fair chance.** It has the same model, rules and report format, and sees every
  metric plus up to 200 log lines, errors first. If the agent can't beat that, the tools aren't earning
  their cost.
- **"Not enough evidence" is a valid answer.** A confident wrong cause is worse than an honest gap.

## Guardrails

| Risk | What stops it | Test |
| --- | --- | --- |
| The agent changes something | Built-in tools are off; only five read-only tools are offered | `test_the_model_is_offered_only_the_evidence_tools` |
| It invents evidence | Every citation is checked against the case and the run | `test_an_invented_citation_is_caught` |
| It runs too long | Turn limit | `test_the_turn_limit_stops_a_run` |
| It costs too much | Spending limit, which the SDK estimates and can slightly pass | `test_the_spending_limit_stops_a_run` |
| A log line gives it instructions | The prompt says logs are data, and there is nothing harmful it could do | Whether the agent ignores it is not tested yet; the shop can now plant one (`order_note`) |

Every run saves its tool calls, results, time and cost in `runs/`.

`make test` includes a full run against a scripted stand-in for Claude. That proves the parts fit
together. It says nothing about how well the agent reasons.

## Known limits

- The shop is small and each case has one fault. Real incidents are messier.
- Some faults are simulated: the "disk" is a size limit in code, the memory limit is enforced by the
  service itself, and the card provider is a stand-in.
- The cases here were recorded with local processes. The Docker setup is checked for valid
  configuration but hasn't had a full recording run yet.

## What's next

See [docs/plan.md](docs/plan.md). Built with Claude's help.
