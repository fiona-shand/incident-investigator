# Eval results

2026-12-23 · hard cases · model `claude-haiku-5-5` · commit `26e9802` · total cost $0.43 (SDK estimate)

|  | Correct | Likely range | Cases always right | Wrong but highly confident | Runs with bad citations | Cost per run | Time per run |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Agent with tools | **27 of 36** (75%) | 59% to 86% | 5 of 12 | 0 | 6 | $0.006 | 24 s |
| Baseline: one prompt, no tools | **30 of 36** (83%) | 68% to 92% | 8 of 12 | 0 | 21 | $0.006 | 18 s |

The likely range is a 95% interval. With this few cases, small differences can be luck.

## By case

| Case | Agent with tools | Baseline: one prompt, no tools |
| --- | --- | --- |
| hard-01 | 3 of 3 | 3 of 3 |
| hard-02 | 1 of 3: no report | 1 of 3: no report |
| hard-03 | 1 of 3: said bad_deploy, expected missing_index | 3 of 3 |
| hard-04 | 3 of 3 | 3 of 3 |
| hard-05 | 2 of 3: no report | 2 of 3: said not_enough_evidence, expected cause_found |
| hard-06 | 2 of 3: no report | 3 of 3 |
| hard-07 | 2 of 3: said bad_deploy, expected retry_storm | 3 of 3 |
| hard-08 | 3 of 3 | 3 of 3 |
| hard-09 | 3 of 3 | 2 of 3: no report |
| hard-10 | 2 of 3: said not_enough_evidence, expected no_fault | 1 of 3: said cause_found, expected no_fault; said not_enough_evidence, expected no_fault |
| hard-11 | 2 of 3: said cause_found, expected not_enough_evidence | 3 of 3 |
| hard-12 | 3 of 3 | 3 of 3 |

