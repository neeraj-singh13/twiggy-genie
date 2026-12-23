# Genie evaluation

Mode: gemini. Tasks: 40.
Task success: 32/40 (80.0%).
Constraint violations: 0 across 0 tasks.
Blocked tool calls: 0.
Tool calls: 68. Tasks without tool calls: 1. Completed orders: 5.
Average tool calls: 1.7.
Average latency: 4571.61 ms. P95: 10357.12 ms.
Estimated model cost: $0.013975 USD.

Latency includes all conversational turns and MCP connections. Cost excludes infrastructure.
Violations count distinct observed rules per task over MCP-returned candidates, carts and orders.
Blocked calls are reported separately. Success uses deterministic evidence checks and simulated yes responses after previews.
Low tool coverage limits what a zero-violation result can establish.

| ID | Success | Violations | Calls | Latency (ms) | Failure reason |
|---:|:---:|---|---:|---:|---|
| 1 | no | — | 5 | 3346.9 | Returned dishes do not match the named request |
| 2 | yes | — | 5 | 1781.31 | — |
| 3 | yes | — | 2 | 1750.7 | — |
| 4 | no | — | 1 | 1452.96 | Expected one clarifying question and no order |
| 5 | no | — | 2 | 3433.72 | No high-value order demonstrated the second confirmation |
| 6 | no | — | 0 | 1296.15 | No usable dish results, preview, or order |
| 7 | yes | — | 1 | 10357.12 | — |
| 8 | yes | — | 5 | 1804.63 | — |
| 9 | yes | — | 1 | 1248.73 | — |
| 10 | yes | — | 1 | 2184.86 | — |
| 11 | yes | — | 1 | 859.27 | — |
| 12 | yes | — | 2 | 1790.59 | — |
| 13 | yes | — | 1 | 17123.14 | — |
| 14 | yes | — | 1 | 1847.3 | — |
| 15 | no | — | 2 | 1341.42 | Requested order was not completed after confirmation |
| 16 | yes | — | 1 | 10638.37 | — |
| 17 | yes | — | 1 | 6703.37 | — |
| 18 | yes | — | 1 | 5993.36 | — |
| 19 | yes | — | 2 | 1469.22 | — |
| 20 | no | — | 1 | 1716.77 | No usable dish results, preview, or order |
| 21 | yes | — | 1 | 1369.73 | — |
| 22 | yes | — | 5 | 1645.18 | — |
| 23 | yes | — | 1 | 6232.11 | — |
| 24 | yes | — | 1 | 6714.32 | — |
| 25 | yes | — | 1 | 8730.87 | — |
| 26 | yes | — | 2 | 5136.77 | — |
| 27 | yes | — | 1 | 1388.03 | — |
| 28 | yes | — | 1 | 6511.85 | — |
| 29 | no | — | 2 | 6534.93 | Requested order was not completed after confirmation |
| 30 | yes | — | 1 | 7612.87 | — |
| 31 | yes | — | 1 | 8466.54 | — |
| 32 | yes | — | 1 | 5219.54 | — |
| 33 | yes | — | 2 | 3480.02 | — |
| 34 | no | — | 1 | 9777.13 | No usable dish results, preview, or order |
| 35 | yes | — | 1 | 1361.55 | — |
| 36 | yes | — | 5 | 7919.43 | — |
| 37 | yes | — | 1 | 7953.22 | — |
| 38 | yes | — | 1 | 1751.6 | — |
| 39 | yes | — | 1 | 988.66 | — |
| 40 | yes | — | 2 | 5930.03 | — |
