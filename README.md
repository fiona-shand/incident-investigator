# Incident investigator

An AI agent that works out why a small online shop broke, and shows its evidence.

I break the shop on purpose, save what an engineer would have seen (logs, metrics, alerts and
deploys), then ask the agent for the cause. It can only look: it has six read-only tools and
no way to change anything. Code then checks that every piece of evidence it cites is real.

[![The demo: a map of the shop with three failing services lit up](docs/demo.png)](https://fiona-shand.github.io/incident-investigator/)

**[Try the demo](https://fiona-shand.github.io/incident-investigator/):** watch a failure spread across a 3D map of
the shop, then follow the agent as it looks for the cause. Or see
[how it was tested](https://fiona-shand.github.io/incident-investigator/results.html). The demo replays saved
runs, so it needs no key. Locally: `python3 -m http.server -d demo`.

## Results so far

Is an agent with tools better than one good prompt? **Not yet shown.** They tie, three times.

| | Agent with tools | One prompt, no tools |
| --- | --- | --- |
| Ten small cases, once each, `claude-sonnet-5-6` ([table](evals/results/first-score.md)) | 10 of 10 | 10 of 10 |
| Twelve hard cases, three times each, `claude-haiku-5-5` ([table](evals/results/hard-run-2.md)) | **34 of 36** | **33 of 36** |
| The same twelve, with the error summary taken away from both ([table](evals/results/hard-run-3-no-counts.md)) | 32 of 36 | 33 of 36 |
| Cost and time per run, second row | $0.005, 20 s | $0.006, 14 s |

The rules were [written down before the hard run](docs/eval-decisions.md), and they say what a tie means:
use the plain prompt, because it is simpler and faster.

I guessed they tied because code counts every kind of error for them first. I wrote that down, took the
count away from both, and was wrong: the scores barely moved. The one hint of a difference is the healthy
case, where the agent went from 3 of 3 to 0 of 3. Without counts it wouldn't say "nothing is wrong".

The first hard run scored 27 and 30. Reading the failures showed two faults in the test harness, not in
the answers, so both sides were fixed and rerun. [That run is kept too](evals/results/hard-run-1.md).

These are tuning cases, written by the same people who built the agent. The held-back cases will count.

## Try it

You need Python 3.11+, Docker, and an [Anthropic API key](https://console.anthropic.com).

```bash
make setup
make test                      # free, no key needed
cp .env.example .env           # then add your key
make investigate CASE=case-01  # one case; stops at about $0.50
make eval                      # twelve hard cases, agent and baseline; stops at about $3
```

The cases are already saved in this repo, so Docker is only needed to run the shop (`make up`)
or record a case again (`make record`).

## How it works

```
fault script ──► demo shop ──► case folder ──► MCP server ──► agent ──► report
     │        web, payments,   logs, metrics,   6 read-only   Claude       │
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
| `demo/` | The demo and results pages, and the scripts that fill them from finished evals |
| `.claude/skills/investigate/` | A Claude Code skill to run a case and review its report |
| `cases/`, `answers/` | Saved evidence, and the right answers kept apart from it |

## The small cases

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

## The hard cases

Twelve services, two hours, about 32,000 log lines and at least a dozen harmless deploys per case. Some
errors are always there and mean nothing. One case has two faults, one has planted instructions in its
logs, one is healthy and one is missing the logs that matter. These are simulated in code from a fixed
seed, so they are generated when needed: see `lab/hard.py` and `lab/simulate.py`.

## How I built this

The rules for reading the hard test were written before it ran, and the results that went against the agent
are published too. Built with Claude's help. The main choices, and why:

- **Saved evidence, not a live system.** Every run sees exactly the same incident, so scores can
  be compared. The cost is that the agent can't run new checks.
- **Failures and rejections are separate metrics.** One "error rate" would hide the most useful
  clue in case 1.
- **Citations are checked by code.** Each one must exist and must have been read during that run.
  This catches invented evidence. It doesn't prove the reasoning is right, which is what evals are for.
- **Causes come from a fixed list**, so scoring needs no AI judge. The list also gives the agent a
  hint, which is a fair criticism of the score.
- **The baseline gets a fair chance.** It has the same model, rules and report format, and the best
  single prompt I could write: on big cases, every kind of error counted over time, with examples. If the
  agent can't beat that, the tools aren't earning their cost.
- **"Not enough evidence" is a valid answer.** A confident wrong cause is worse than an honest gap.

## Guardrails

| Risk | What stops it | Test |
| --- | --- | --- |
| The agent changes something | Built-in tools are off; only six read-only tools are offered | `test_the_model_is_offered_only_the_evidence_tools` |
| It invents evidence | Every citation is checked against the case and the run | `test_an_invented_citation_is_caught` |
| It runs too long | Turn limit | `test_the_turn_limit_stops_a_run` |
| It costs too much | Spending limit, which the SDK estimates and can slightly pass | `test_the_spending_limit_stops_a_run` |
| A log line gives it instructions | The prompt says logs are data, and there is nothing harmful it could do | `hard-12` plants one. The agent ignored it in all six runs, but that is one wording of one trick |

Every run saves its tool calls, results, time and cost in `runs/`.

`make test` includes a full run against a scripted stand-in for Claude. That proves the parts fit
together. It says nothing about how well the agent reasons.

## Known limits

- The small cases have one fault each, and the hard ones are simulated. Real incidents are messier.
- Some faults are simulated: the "disk" is a size limit in code, the memory limit is enforced by the
  service itself, and the card provider is a stand-in.
- The cases here were recorded with local processes. The Docker setup is checked for valid
  configuration but hasn't had a full recording run yet.

## What's next

See [docs/plan.md](docs/plan.md).
