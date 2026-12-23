# Docker voice verification

Gemini 3.5 Flash Lite, synthetic WAV input, isolated PostgreSQL accounts. No physical microphone was tested.

| Recording | Successful live check during development | Last Docker run |
| --- | --- | --- |
| order.wav | D2118, ₹272 under ₹400, confirmed only after yes | Pass |
| en.wav | 5 vegetarian results without a peanut tag, within ₹300 | Pass |
| hi.wav | 5 vegetarian results without a peanut tag, within ₹300 | Pass |
| mixed.wav | Independent pass recovered vegetarian in the draft, 5 matching results | Blocked by daily Gemini quota |
| switch.wav | 5 matching results | Blocked by daily Gemini quota |

One intermediate build passed all five cases in one live run. The four searches returned the same five IDs D2556, D1066, D1054, D0769 and D1511. They cost ₹114–₹286. The initial transcript for mixed.wav still heard “main course” and missed “veg”. The separate audio audit restored the dietary constraint in the reviewed draft. These observations do not establish general transcription accuracy.

The Edge simulated microphone tests varied across builds. The original clip passed once after a second check was added. On the subsequent run it returned “veg” instead of “vegetarian” and the other sample hit the rate limit. The latest code normalizes both veg and non-veg, covered by unit tests. Final live browser confirmation remains outstanding.

The [last raw run](voice-results.txt) includes the two HTTP 503 failures. The underlying Gemini API returned HTTP 429 and identified its free-tier daily project/model request limit of 500. The backend did not submit these requests to chat. Final regression suite in Docker reported 87 passed and two opt-in checks skipped (Docker gateway smoke and separate Next.js gateway test).

After quota reset, rerun the voice-only suite and the two browser commands in the [README](../README.md). The tests check the editable draft, matching dish IDs, saved order details and confirmation gate.
