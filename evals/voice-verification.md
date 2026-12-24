# Docker voice verification

Gemini 3.5 Flash Lite, synthetic WAV input, isolated PostgreSQL accounts. No physical microphone was tested.

| Recording | Successful live check during development | Recorded Docker result |
| --- | --- | --- |
| order.wav | D2118, ₹272 under ₹400, confirmed only after yes | Pass |
| en.wav | 5 vegetarian results without a peanut tag, within ₹300 | Pass |
| hi.wav | 5 vegetarian results without a peanut tag, within ₹300 | Pass |
| mixed.wav | Independent pass recovered vegetarian in the draft, 5 matching results | Pass after quota reset |
| switch.wav | 5 matching results | Pass after quota reset |

One intermediate build passed all five cases in one live run. The four searches returned the same five IDs D2556, D1066, D1054, D0769 and D1511. They cost ₹114–₹286. The initial transcript for mixed.wav still heard “main course” and missed “veg”. The separate audio audit restored the dietary constraint in the reviewed draft. These observations do not establish general transcription accuracy.

## Hinglish recheck

An earlier run hit Gemini’s daily quota for both Hinglish recordings. The backend returned HTTP 503 and did not send those requests to chat. An earlier Edge check also rejected the wording “veg” in place of “vegetarian”.

After the quota reset, both recordings passed in Docker and Edge. The checks verified vegetarian results, no listed peanut allergen, a ₹300 cap and zero orders. The Docker transcript for mixed.wav missed the diet, while the reviewed draft included it.

| Recording | Backend log | Simulated microphone log |
| --- | --- | --- |
| mixed.wav | [Docker](hinglish-20261223-1215/docker-mixed.txt) | [Edge](hinglish-20261223-1215/edge-mixed.txt) |
| switch.wav | [Docker](hinglish-20261223-1215/docker-switch.txt) | [Edge](hinglish-20261223-1215/edge-switch.txt) |

The [README](../README.md) includes instructions to reproduce the voice and browser checks.
