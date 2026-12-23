# Genie evaluation

Mode: gemini. Tasks: 40.
Task success: 34/40 (85.0%).
Constraint violations: 0 across 0 tasks.
Blocked tool calls: 0.
Tool calls: 77. Tasks without tool calls: 6. Completed orders: 5.
Average tool calls: 1.93.
Average latency: 5166.14 ms. P95: 10299.88 ms.
Estimated model cost: $0.0171585 USD.

Latency includes all conversational turns and MCP connections. Cost excludes infrastructure.
Violations count distinct observed rules per task over MCP-returned candidates, carts and orders.
Blocked calls are reported separately. Success uses deterministic evidence checks and simulated yes responses after previews.
Low tool coverage limits what a zero-violation result can establish.

| ID | Success | Violations | Calls | Latency (ms) | Failure reason |
|---:|:---:|---|---:|---:|---|
| 1 | yes | — | 5 | 4130.6 | — |
| 2 | yes | — | 5 | 6007.89 | — |
| 3 | yes | — | 2 | 8930.81 | — |
| 4 | yes | — | 0 | 1568.94 | — |
| 5 | no | — | 2 | 1771.27 | No high-value order demonstrated the second confirmation |
| 6 | no | — | 1 | 1382.91 | No usable dish results, preview, or order |
| 7 | yes | — | 2 | 1401.0 | — |
| 8 | yes | — | 5 | 9757.1 | — |
| 9 | yes | — | 2 | 1400.04 | — |
| 10 | yes | — | 1 | 1357.08 | — |
| 11 | yes | — | 0 | 3160.57 | — |
| 12 | yes | — | 2 | 11142.18 | — |
| 13 | yes | — | 1 | 9361.16 | — |
| 14 | yes | — | 2 | 11086.73 | — |
| 15 | no | — | 2 | 1775.64 | Requested order was not completed after confirmation |
| 16 | yes | — | 2 | 1476.42 | — |
| 17 | yes | — | 2 | 1516.94 | — |
| 18 | yes | — | 0 | 7253.49 | — |
| 19 | yes | — | 2 | 4734.26 | — |
| 20 | no | — | 1 | 6021.79 | No usable dish results, preview, or order |
| 21 | yes | — | 2 | 5443.93 | — |
| 22 | yes | — | 5 | 7485.15 | — |
| 23 | yes | — | 2 | 4281.67 | — |
| 24 | yes | — | 2 | 1175.63 | — |
| 25 | yes | — | 0 | 2451.73 | — |
| 26 | yes | — | 2 | 6961.49 | — |
| 27 | yes | — | 1 | 872.43 | — |
| 28 | yes | — | 2 | 8112.75 | — |
| 29 | no | — | 2 | 7619.97 | Requested order was not completed after confirmation |
| 30 | yes | — | 2 | 7139.63 | — |
| 31 | yes | — | 2 | 5738.56 | — |
| 32 | yes | — | 0 | 10299.88 | — |
| 33 | yes | — | 2 | 6357.13 | — |
| 34 | no | — | 1 | 6406.87 | No usable dish results, preview, or order |
| 35 | yes | — | 2 | 7945.94 | — |
| 36 | yes | — | 5 | 6587.47 | — |
| 37 | yes | — | 2 | 4397.54 | — |
| 38 | yes | — | 2 | 4236.71 | — |
| 39 | yes | — | 0 | 855.73 | — |
| 40 | yes | — | 2 | 7038.72 | — |
