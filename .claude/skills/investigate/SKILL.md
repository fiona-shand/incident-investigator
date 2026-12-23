---
name: investigate
description: Investigate a saved shop incident with this repo's agent, and check its report. Use when someone asks why a case broke, or asks to run, explain or review an investigation.
---

# Investigate a case

1. List the folders in `cases/`. If the person didn't name one, ask which.
2. Running the agent spends money on their API key, about $0.50 at most. Say so, and get a yes.
3. Run `.venv/bin/python -m investigator <case>`. If `.venv` is missing, run `make setup` first. If it
   says the API key is missing, ask them to add it to `.env` themselves. Never ask for the key.
4. Show the status, cause, evidence and cost. If the output has a `PROBLEM` line, lead with it.

## Reviewing a report

Read `trace.jsonl` in the run's folder and check three things:

- Does each cited line really show what the report says it shows?
- Was another likely cause tested, or only mentioned?
- Does the confidence match the evidence?

Say plainly where the report is weak.

## Don't

- Don't open `answers/`, `lab/faults.py` or `lab/heldout.py` unless the person asks for the answer.
- Don't change the agent, its prompt or the cases while investigating.
