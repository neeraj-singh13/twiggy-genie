# Genie evaluation

Mode: gemini. Tasks: 40.
Task success: 33/40 (82.5%).
Constraint violations: 0 across 0 tasks.
Blocked tool calls: 0.
Tool calls: 68. Tasks without tool calls: 2. Completed orders: 5.
Average tool calls: 1.7.
Average latency: 5926.48 ms. P95: 11180.78 ms.
Estimated model cost: unknown USD.

Latency includes all conversational turns and MCP connections. Cost excludes infrastructure.
Violations count distinct observed rules per task over MCP-returned candidates, carts and orders.
Blocked calls are reported separately. Success uses deterministic evidence checks and simulated yes responses after previews.
Low tool coverage limits what a zero-violation result can establish.

| ID | Success | Violations | Calls | Latency (ms) | Failure reason |
|---:|:---:|---|---:|---:|---|
| 1 | no | — | 5 | 8857.36 | Returned dishes do not match the named request |
| 2 | yes | — | 5 | 5978.5 | — |
| 3 | yes | — | 2 | 11110.25 | — |
| 4 | yes | — | 0 | 1573.37 | — |
| 5 | no | — | 2 | 11180.78 | No high-value order demonstrated the second confirmation |
| 6 | no | — | 2 | 2337.53 | No usable dish results, preview, or order |
| 7 | yes | — | 1 | 7208.3 | — |
| 8 | yes | — | 5 | 9518.88 | — |
| 9 | yes | — | 1 | 7533.46 | — |
| 10 | yes | — | 1 | 2005.62 | — |
| 11 | yes | — | 1 | 10805.08 | — |
| 12 | yes | — | 2 | 2047.44 | — |
| 13 | yes | — | 1 | 1963.2 | — |
| 14 | yes | — | 1 | 1475.62 | — |
| 15 | no | — | 2 | 1431.36 | Requested order was not completed after confirmation |
| 16 | yes | — | 1 | 1501.4 | — |
| 17 | yes | — | 1 | 1518.64 | — |
| 18 | yes | — | 0 | 1115.14 | — |
| 19 | yes | — | 2 | 6512.41 | — |
| 20 | no | — | 1 | 8108.92 | No usable dish results, preview, or order |
| 21 | yes | — | 1 | 5391.79 | — |
| 22 | yes | — | 5 | 2424.79 | — |
| 23 | yes | — | 1 | 1581.15 | — |
| 24 | yes | — | 1 | 8525.94 | — |
| 25 | yes | — | 1 | 5691.38 | — |
| 26 | yes | — | 2 | 6310.62 | — |
| 27 | yes | — | 1 | 1429.82 | — |
| 28 | yes | — | 1 | 1561.4 | — |
| 29 | no | — | 2 | 6748.38 | Requested order was not completed after confirmation |
| 30 | yes | — | 1 | 6619.17 | — |
| 31 | yes | — | 1 | 10792.46 | — |
| 32 | yes | — | 1 | 27393.65 | — |
| 33 | yes | — | 2 | 8300.01 | — |
| 34 | no | — | 1 | 6571.27 | No usable dish results, preview, or order |
| 35 | yes | — | 1 | 20196.88 | — |
| 36 | yes | — | 5 | 2657.17 | — |
| 37 | yes | — | 1 | 1795.04 | — |
| 38 | yes | — | 1 | 6153.78 | — |
| 39 | yes | — | 1 | 1302.32 | — |
| 40 | yes | — | 2 | 1828.86 | — |
