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

[Run 1](../evals/results/hard-run-1.md): agent 27 of 36, baseline 30 of 36, on `claude-haiku-5-5`. Two
faults in the harness hurt both sides, so it isn't a fair reading of either. No case was changed.

| Problem | Effect | Fix, for both sides |
| --- | --- | --- |
| The report had a long text field in the middle. The model often garbled the field after it | 7 of the 15 misses were "no report", and the ones checked held a right answer | Lists first, long text last |
| Metric refs were printed in the same string as their time and value, so the model copied all three | 27 runs were marked for bad citations that were really a real ref with extra text | Ref, time and value are now separate |

Runs also go four at a time now, which makes the eval faster. The remaining misses in run 1 were real
ones, such as calling a missing index a bad deploy. Nothing was tuned for those.

## Run 2: a tie

[Run 2](../evals/results/hard-run-2.md): agent 34 of 36, baseline 33 of 36, for $0.39 in total. No bad
citations and no missing reports on either side. By the rules above, that is a tie, so on this evidence
the plain prompt is the better choice.

- **The agent's two misses were both hard-03.** It called a dropped index a bad deploy. In the one that
  could be read in full, it had the right service and the right deploy, but not the kind of fault.
- **The baseline's three misses were spread out:** hard-01, hard-07 and hard-10, once each. One was wrong
  with high confidence.
- **What we can't say:** that either is better. One run apart out of 36 is noise.

Not tuned after this: changing the prompt to fix hard-03 would only teach the agent this case.

## Run 3: why do they tie? (written before running it)

**Question:** is the error summary doing the work? It is code that groups similar log lines and counts
them over time. The agent has it as a tool, and the baseline has it pasted in.

**Test:** take it away from both. The agent loses `count_logs` but can still search. The baseline gets 150
warnings and errors spread over the two hours instead. Same cases, model, rules and three runs each.

**Prediction:** both get worse, and the baseline gets worse by more, because the agent can go and look.

- **Agent ahead by five or more runs of 36:** tools matter when nobody has prepared the evidence.
- **Both drop about the same:** the summary matters more than who reads it.
- **Neither drops:** the summary wasn't the reason, and the cases may still be too easy.

### What happened: the prediction was wrong

[Run 3](../evals/results/hard-run-3-no-counts.md), $0.50 in total.

| | With the summary | Without it |
| --- | --- | --- |
| Agent | 34 of 36 | 32 of 36 |
| Baseline | 33 of 36 | 33 of 36 |

Neither dropped by more than luck could explain, so the summary isn't why they tie. The likelier reading
is the third one above: metrics, deploys and a sample of errors are enough to solve these cases.

- **One pattern worth testing:** on the healthy case the agent went from 3 of 3 to 0 of 3, answering "not
  enough evidence" each time. Counting may matter most for showing that nothing is wrong. That is one
  case, noticed afterwards, so it is an idea and not a finding.
- **Next:** more cases from someone else, not more variations on these. Running the same twelve again would
  only make it easier to fool ourselves.
