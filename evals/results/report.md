# Genie evaluation

Mode: gemini. Tasks: 40.
Task success: 33/40 (82.5%).
Constraint violations: 0 across 0 tasks.
Blocked tool calls: 0.
Tool calls: 66. Tasks without tool calls: 3. Completed orders: 5.
Average tool calls: 1.65.
Average latency: 5675.13 ms. P95: 17471.13 ms.
Estimated model cost: unknown USD.

Latency includes all conversational turns and MCP connections. Cost excludes infrastructure.
Violations count distinct observed rules per task over MCP-returned candidates, carts and orders.
Blocked calls are reported separately. Success uses deterministic evidence checks and simulated yes responses after previews.
Low tool coverage limits what a zero-violation result can establish.

| ID | Success | Violations | Calls | Latency (ms) | Failure reason |
|---:|:---:|---|---:|---:|---|
| 1 | no | — | 5 | 5037.61 | Returned dishes do not match the named request |
| 2 | yes | — | 5 | 3360.95 | — |
| 3 | yes | — | 2 | 2757.49 | — |
| 4 | yes | — | 0 | 20323.37 | — |
| 5 | no | — | 2 | 9853.87 | No high-value order demonstrated the second confirmation |
| 6 | no | — | 0 | 1165.33 | No usable dish results, preview, or order |
| 7 | yes | — | 1 | 13104.82 | — |
| 8 | yes | — | 5 | 3011.71 | — |
| 9 | yes | — | 1 | 1266.06 | — |
| 10 | yes | — | 1 | 1200.84 | — |
| 11 | yes | — | 1 | 1656.38 | — |
| 12 | yes | — | 2 | 1406.34 | — |
| 13 | yes | — | 1 | 1163.23 | — |
| 14 | yes | — | 1 | 2004.89 | — |
| 15 | no | — | 2 | 2357.81 | Requested order was not completed after confirmation |
| 16 | yes | — | 1 | 3143.5 | — |
| 17 | yes | — | 1 | 3962.15 | — |
| 18 | yes | — | 1 | 1987.21 | — |
| 19 | yes | — | 2 | 10248.52 | — |
| 20 | no | — | 1 | 1391.51 | No usable dish results, preview, or order |
| 21 | yes | — | 1 | 2647.18 | — |
| 22 | yes | — | 5 | 2612.46 | — |
| 23 | yes | — | 1 | 4264.26 | — |
| 24 | yes | — | 1 | 21001.6 | — |
| 25 | yes | — | 1 | 7417.4 | — |
| 26 | yes | — | 2 | 11198.16 | — |
| 27 | yes | — | 1 | 12239.12 | — |
| 28 | yes | — | 1 | 8705.76 | — |
| 29 | no | — | 2 | 9257.02 | Requested order was not completed after confirmation |
| 30 | yes | — | 1 | 13371.95 | — |
| 31 | yes | — | 1 | 1965.42 | — |
| 32 | yes | — | 0 | 1306.47 | — |
| 33 | yes | — | 2 | 7714.67 | — |
| 34 | no | — | 1 | 2057.42 | No usable dish results, preview, or order |
| 35 | yes | — | 1 | 1683.57 | — |
| 36 | yes | — | 5 | 2390.74 | — |
| 37 | yes | — | 1 | 2422.25 | — |
| 38 | yes | — | 1 | 1212.33 | — |
| 39 | yes | — | 1 | 17471.13 | — |
| 40 | yes | — | 2 | 5662.87 | — |
