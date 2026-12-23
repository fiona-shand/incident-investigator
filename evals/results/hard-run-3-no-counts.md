# Eval results

2026-12-23 · hard cases, no error counts · model `claude-haiku-5-5` · commit `8677764` · total cost $0.50 (SDK estimate)

|  | Correct | Likely range | Cases always right | Wrong but highly confident | Runs with bad citations | Cost per run | Time per run |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Agent with tools | **32 of 36** (89%) | 75% to 96% | 10 of 12 | 0 | 2 | $0.006 | 22 s |
| Baseline: one prompt, no tools | **33 of 36** (92%) | 78% to 97% | 10 of 12 | 1 | 0 | $0.008 | 15 s |

The likely range is a 95% interval. With this few cases, small differences can be luck.

## By case

| Case | Agent with tools | Baseline: one prompt, no tools |
| --- | --- | --- |
| hard-01 | 3 of 3 | 3 of 3 |
| hard-02 | 3 of 3 | 3 of 3 |
| hard-03 | 2 of 3: said bad_deploy, expected missing_index | 3 of 3 |
| hard-04 | 3 of 3 | 3 of 3 |
| hard-05 | 3 of 3 | 3 of 3 |
| hard-06 | 3 of 3 | 3 of 3 |
| hard-07 | 3 of 3 | 3 of 3 |
| hard-08 | 3 of 3 | 3 of 3 |
| hard-09 | 3 of 3 | 1 of 3: said other, expected bad_deploy |
| hard-10 | 0 of 3: said not_enough_evidence, expected no_fault | 2 of 3: said not_enough_evidence, expected no_fault |
| hard-11 | 3 of 3 | 3 of 3 |
| hard-12 | 3 of 3 | 3 of 3 |

