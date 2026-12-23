# Eval decisions

Written before the hard set was run, so the results can't shape the rules.

## What the first eval showed

On the ten small cases, the agent and a single plain prompt both got 10 of 10. The cases were too
easy: each one fits in a single prompt with the errors listed first. That score says nothing about
whether the agent is worth having.

## What the hard set changes

| Decision | Why |
| --- | --- |
| Two hours of evidence, 12 services, tens of thousands of log lines | It can't be pasted into one prompt, so choosing what to look at starts to matter |
| 12 or more harmless deploys per case, some just before the failure | "Blame the last deploy" stops working |
| Errors that are always there | An error is only a clue if it changed |
| One case with two faults, one with planted instructions, one healthy, one with missing logs | Real incidents mislead |
| Simulated, from a fixed seed | Two hours can't be recorded cheaply. The ten small cases stay as the ones from real services |
| A strong baseline | Same model and rules. It gets every alert and deploy, metrics for the whole two hours, and a summary of every kind of log line with examples. Beating a weak baseline would prove nothing |
| A light model for both | Cheaper, and it leaves room for a difference to show |
| Plain-code scoring | The same report always gets the same score |

## How we'll read it

- **Agent clearly ahead:** the tools earn their cost at this size.
- **Tie:** use the plain prompt. It is simpler and faster.
- **Baseline ahead:** say so, and find out what the agent wasted its turns on.

Twelve cases are few. A gap of one or two cases is noise, so any claim needs repeats and the held-back
cases. No case is changed after it has been run, except to fix a mistake in the case itself, and any
such fix is listed below.

## Changes after the first hard run

None yet.
