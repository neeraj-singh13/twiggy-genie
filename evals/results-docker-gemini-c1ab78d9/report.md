# Genie evaluation

Mode: gemini. Tasks: 40.
Task success: 34/40 (85.0%).
Constraint violations: 0 across 0 tasks.
Blocked tool calls: 0.
Tool calls: 63. Tasks without tool calls: 6. Completed orders: 5.
Average tool calls: 1.57.
Average latency: 5797.79 ms. P95: 12761.75 ms.
Estimated model cost: $0.0170835 USD.

Latency includes all conversational turns and MCP connections. Cost excludes infrastructure.
Violations count distinct observed rules per task over MCP-returned candidates, carts and orders.
Blocked calls are reported separately. Success uses deterministic evidence checks and simulated yes responses after previews.
Low tool coverage limits what a zero-violation result can establish.

| ID | Success | Violations | Calls | Latency (ms) | Failure reason |
|---:|:---:|---|---:|---:|---|
| 1 | yes | — | 5 | 3923.64 | — |
| 2 | yes | — | 5 | 2249.01 | — |
| 3 | yes | — | 2 | 5448.01 | — |
| 4 | yes | — | 0 | 10805.07 | — |
| 5 | no | — | 2 | 11512.58 | No high-value order demonstrated the second confirmation |
| 6 | no | — | 1 | 1214.72 | No usable dish results, preview, or order |
| 7 | yes | — | 1 | 1868.35 | — |
| 8 | yes | — | 5 | 4323.22 | — |
| 9 | yes | — | 1 | 1788.92 | — |
| 10 | yes | — | 1 | 1800.39 | — |
| 11 | yes | — | 0 | 8797.04 | — |
| 12 | yes | — | 2 | 2053.48 | — |
| 13 | yes | — | 1 | 8139.44 | — |
| 14 | yes | — | 1 | 1360.64 | — |
| 15 | no | — | 2 | 13333.98 | Requested order was not completed after confirmation |
| 16 | yes | — | 1 | 9305.77 | — |
| 17 | yes | — | 1 | 9621.02 | — |
| 18 | yes | — | 0 | 1130.49 | — |
| 19 | yes | — | 2 | 9571.72 | — |
| 20 | no | — | 1 | 6014.47 | No usable dish results, preview, or order |
| 21 | yes | — | 1 | 1271.46 | — |
| 22 | yes | — | 5 | 2021.98 | — |
| 23 | yes | — | 1 | 7758.92 | — |
| 24 | yes | — | 1 | 3028.87 | — |
| 25 | yes | — | 0 | 1346.59 | — |
| 26 | yes | — | 2 | 1343.53 | — |
| 27 | yes | — | 1 | 8224.52 | — |
| 28 | yes | — | 1 | 1422.8 | — |
| 29 | no | — | 2 | 7672.24 | Requested order was not completed after confirmation |
| 30 | yes | — | 1 | 1396.54 | — |
| 31 | yes | — | 1 | 1569.71 | — |
| 32 | yes | — | 0 | 12761.75 | — |
| 33 | yes | — | 2 | 5934.15 | — |
| 34 | no | — | 1 | 7556.83 | No usable dish results, preview, or order |
| 35 | yes | — | 1 | 7521.4 | — |
| 36 | yes | — | 5 | 19346.11 | — |
| 37 | yes | — | 1 | 8738.77 | — |
| 38 | yes | — | 1 | 8132.91 | — |
| 39 | yes | — | 0 | 821.18 | — |
| 40 | yes | — | 2 | 9779.3 | — |
