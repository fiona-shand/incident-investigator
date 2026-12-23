# Plan

**Goal:** show that an agent can find the real cause of a failure, and be honest about when it can't.

| Step | What "done" means | Status |
| --- | --- | --- |
| 1. One case end to end | The agent investigates case 1 through the MCP server and returns a checked report | Built and tested with a scripted model |
| 2. Measure | Ten tuning cases, a scorer and a baseline; first score saved in `evals/results/` | Built; **first real run needed** |
| 3. Improve | The most common failure is fixed, and both scores are kept | After step 2 |
| 4. Final score | The agent is frozen, then run three times on each of 20 held-back cases | Needs the 20 cases |
| 5. Publish | README leads with results and a demo; "Where it fails" covers three real misses | Last; the Claude skill is written |

## What needs a person

1. **Run the first eval** with a personal API key: `make eval`, then
   `.venv/bin/python -m evals --save first-score` to keep a run.
2. **Read every miss.** `runs/eval-*/runs/<case>/trace.jsonl` shows each step the agent took. Write
   down why it went wrong before changing anything.
3. **Write the 20 held-back cases.** See [writing-cases.md](writing-cases.md). Whoever tunes the agent
   shouldn't see them first, and that includes an AI.
4. **Decide what to change** after the first score.

## Rules

- Never tune on held-back cases. If one is looked at, it becomes a tuning case and gets replaced.
- Report the first score next to the final one, and say what changed between them.
- If the baseline wins, say so.
