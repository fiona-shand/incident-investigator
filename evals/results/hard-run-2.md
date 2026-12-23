# Eval results

2026-12-23 · hard cases · model `claude-haiku-5-5` · commit `6cc356d` · total cost $0.39 (SDK estimate)

|  | Correct | Likely range | Cases always right | Wrong but highly confident | Runs with bad citations | Cost per run | Time per run |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Agent with tools | **34 of 36** (94%) | 82% to 98% | 11 of 12 | 0 | 0 | $0.005 | 20 s |
| Baseline: one prompt, no tools | **33 of 36** (92%) | 78% to 97% | 9 of 12 | 1 | 0 | $0.006 | 14 s |

The likely range is a 95% interval. With this few cases, small differences can be luck.

## By case

| Case | Agent with tools | Baseline: one prompt, no tools |
| --- | --- | --- |
| hard-01 | 3 of 3 | 2 of 3: said other, expected bad_deploy |
| hard-02 | 3 of 3 | 3 of 3 |
| hard-03 | 1 of 3: said bad_deploy, expected missing_index | 3 of 3 |
| hard-04 | 3 of 3 | 3 of 3 |
| hard-05 | 3 of 3 | 3 of 3 |
| hard-06 | 3 of 3 | 3 of 3 |
| hard-07 | 3 of 3 | 2 of 3: said config_limit, expected retry_storm |
| hard-08 | 3 of 3 | 3 of 3 |
| hard-09 | 3 of 3 | 3 of 3 |
| hard-10 | 3 of 3 | 2 of 3: said not_enough_evidence, expected no_fault |
| hard-11 | 3 of 3 | 3 of 3 |
| hard-12 | 3 of 3 | 3 of 3 |

