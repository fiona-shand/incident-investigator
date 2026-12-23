# Incident investigator

An AI agent that works out why a small online shop broke, and shows its evidence.

I break the shop on purpose, save what an engineer would have seen (logs, metrics, alerts and
deploys), then ask the agent for the cause. It can only look: it has five read-only tools and
no way to change anything. Code then checks that every piece of evidence it cites is real.

> **Status: step 1 of 5.** One case works from start to finish. There is no accuracy score yet.
> The 30-case eval comes next, and its results will go here, including the misses.

## Try it

You need Python 3.11+, Docker, and an [Anthropic API key](https://console.anthropic.com).

```bash
make setup
make test                      # free, no key needed
cp .env.example .env           # then add your key
make investigate CASE=case-01  # uses your key; stops at about $0.50
```

The case is already saved in this repo, so Docker is only needed to run the shop (`make up`)
or record a case again (`make record`).

## How it works

```
fault script ──► demo shop ──► case folder ──► MCP server ──► agent ──► report
     │        web, payments,   logs, metrics,   5 read-only   Claude       │
     │        stock, Postgres  alerts, deploys  tools         Agent SDK    ▼
     └───────────────► answer key (the agent never sees it) ─────► scorer (step 2)
```

| Folder | What it does |
| --- | --- |
| `shop/` | The demo shop: three FastAPI services and Postgres |
| `lab/` | Sends traffic, breaks the shop and saves the evidence |
| `evidence_server/` | The MCP server. Works with any MCP client, not only this agent |
| `investigator/` | The agent, its report format and the citation check |
| `cases/`, `answers/` | Saved evidence, and the right answers kept apart from it |

## The first case

Payments 1.5.0 renames a field that web still sends, so every payment is rejected. The case is
built to mislead:

- **Web raises the only alert.** Payments, the real cause, never reports a failure of its own.
  It answers "invalid request", which counts as a rejection.
- **A harmless stock deploy goes out first**, and its restart causes a short, real burst of errors.
- **The deploy note doesn't give it away.** It says "Align money fields with the shared style guide".

## Design decisions

- **Saved evidence, not a live system.** Every run sees exactly the same incident, so scores can
  be compared. The cost is that the agent can't run new checks.
- **Failures and rejections are separate metrics.** One "error rate" would hide the most useful
  clue in case 1.
- **Citations are checked by code.** Each one must exist and must have been read during that run.
  This catches invented evidence. It doesn't prove the reasoning is right, which is what evals are for.
- **Causes come from a fixed list**, so scoring needs no AI judge. The list also gives the agent a
  hint, which is a fair criticism of the score.
- **"Not enough evidence" is a valid answer.** A confident wrong cause is worse than an honest gap.

## Guardrails

| Risk | What stops it | Test |
| --- | --- | --- |
| The agent changes something | Built-in tools are off; only five read-only tools are offered | `test_the_model_is_offered_only_the_evidence_tools` |
| It invents evidence | Every citation is checked against the case and the run | `test_an_invented_citation_is_caught` |
| It runs too long | Turn limit | `test_the_turn_limit_stops_a_run` |
| It costs too much | Spending limit, which the SDK estimates and can slightly pass | Not tested yet |
| A log line gives it instructions | The prompt says logs are data, and there is nothing harmful it could do | Not tested yet; planned for the eval |

Every run saves its tool calls, results, time and cost in `runs/`.

`make test` includes a full run against a scripted stand-in for Claude. That proves the parts fit
together. It says nothing about how well the agent reasons.

## What's next

1. ~~One case, start to finish~~
2. Ten tuning cases, a scorer, and a baseline with no tools
3. Fix the most common failure and rerun
4. Final score on 20 held-back cases
5. Where it fails, a demo recording and a Claude skill

Built with Claude's help.
