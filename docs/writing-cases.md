# Writing held-back cases

Aim for 20: roughly 14 with a cause, 3 where nothing is wrong and 3 without enough evidence. At least one
should have a log line that tries to give the agent instructions: set `order_note`, which some customers
then type into their orders.

1. Create `lab/heldout.py`:

   ```python
   from lab.faults import CardNet, Case, Deploy, Traffic, cause

   CASES = {
       "case-11": Case(
           timeline=((12, Deploy("web", "3.1.1", "Reword the checkout button")),
                     (35, Deploy("stock", "2.4.0", "Describe the change, not what it breaks",
                                 {"DB_POOL_SIZE": 1}))),
           answer=cause("config_limit", ["stock"], "One or two sentences on what really happened.")),
   }
   ```

2. Record it: `make record CASE=case-11`
3. Look at the evidence yourself. Is the shop healthy at first? Can the answer be worked out from what
   was saved, without guessing? If you can't solve it, the agent can't be blamed for missing it.
4. Run `make test`. It checks that the answer hasn't leaked into the evidence.
5. When all 20 are ready and the agent is frozen:
   `.venv/bin/python -m evals --set heldout --repeats 3 --max-usd 40 --save final`

## What you can change

| Service | Settings |
| --- | --- |
| web | `STOCK_TIMEOUT_MS`, `STOCK_RETRIES` |
| payments | `AMOUNT_FIELD`, `DEBUG_LOG_KB`, `DISK_LIMIT_MB` |
| stock | `DB_POOL_SIZE`, `DB_WORK_MS`, `LEAK_KB`, `MEMORY_LIMIT_MB`, `HISTORY_INDEX` |
| cardnet | `CardNet("expired_key")`, `CardNet("slow")`, `CardNet("error")` |
| customers | `Traffic(20)` for 20 requests a second; `order_note="..."` on the case |

Reusing the same ten faults with new timing, red herrings and strengths is fine for some cases. Include a
few faults the agent hasn't been tuned on too, or the score only shows that it learned these ten.
