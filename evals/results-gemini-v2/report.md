# Genie evaluation

Mode: gemini. Tasks: 40.
Task success: 27/40 (67.5%).
Constraint violations: 0 across 0 tasks.
Blocked tool calls: 0.
Tool calls: 56. Tasks without tool calls: 5. Completed orders: 3.
Average tool calls: 1.4.
Average latency: 9771.57 ms. P95: 28644.91 ms.
Estimated model cost: unknown USD.

Latency includes all conversational turns and MCP connections. Cost excludes infrastructure.
Violations count distinct observed rules per task over MCP-returned candidates, carts and orders.
Blocked calls are reported separately. Success uses deterministic evidence checks and simulated yes responses after previews.
Low tool coverage limits what a zero-violation result can establish.

| ID | Success | Violations | Calls | Latency (ms) | Failure reason |
|---:|:---:|---|---:|---:|---|
| 1 | no | — | 0 | 9242.37 | Requested order was not completed after confirmation |
| 2 | no | — | 1 | 7576.53 | Requested order was not completed after confirmation |
| 3 | yes | — | 2 | 1771.98 | — |
| 4 | yes | — | 0 | 28644.91 | — |
| 5 | no | — | 2 | 4636.85 | No high-value order demonstrated the second confirmation |
| 6 | no | — | 0 | 6820.19 | No usable dish results, preview, or order |
| 7 | yes | — | 1 | 22594.54 | — |
| 8 | yes | — | 5 | 8049.84 | — |
| 9 | yes | — | 1 | 6990.97 | — |
| 10 | yes | — | 1 | 6822.64 | — |
| 11 | yes | — | 0 | 1930.04 | — |
| 12 | yes | — | 2 | 7819.09 | — |
| 13 | no | — | 1 | 1446.13 | Returned dishes do not match the named request |
| 14 | yes | — | 1 | 6092.8 | — |
| 15 | no | — | 2 | 5842.77 | Requested order was not completed after confirmation |
| 16 | yes | — | 1 | 1664.82 | — |
| 17 | yes | — | 1 | 6048.26 | — |
| 18 | yes | — | 0 | 6215.19 | — |
| 19 | yes | — | 2 | 7458.76 | — |
| 20 | no | — | 1 | 1741.98 | No usable dish results, preview, or order |
| 21 | yes | — | 1 | 6794.41 | — |
| 22 | yes | — | 5 | 8676.45 | — |
| 23 | yes | — | 1 | 7550.2 | — |
| 24 | yes | — | 1 | 7631.93 | — |
| 25 | no | — | 1 | 6532.19 | Expected one clarifying question and no order |
| 26 | yes | — | 2 | 2304.73 | — |
| 27 | no | — | 1 | 5127.7 | Returned dishes do not match the named request |
| 28 | yes | — | 1 | 2214.02 | — |
| 29 | no | — | 2 | 6197.19 | Requested order was not completed after confirmation |
| 30 | yes | — | 1 | 1644.87 | — |
| 31 | yes | — | 1 | 80704.88 | — |
| 32 | no | — | 1 | 53969.13 | Expected one clarifying question and no order |
| 33 | yes | — | 2 | 3046.1 | — |
| 34 | no | — | 1 | 6445.94 | No usable dish results, preview, or order |
| 35 | yes | — | 1 | 6268.28 | — |
| 36 | yes | — | 5 | 11903.41 | — |
| 37 | yes | — | 1 | 6771.59 | — |
| 38 | yes | — | 1 | 6405.51 | — |
| 39 | no | — | 1 | 9572.9 | Expected one clarifying question and no order |
| 40 | yes | — | 2 | 1690.87 | — |
