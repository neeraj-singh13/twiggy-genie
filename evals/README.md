# Genie evaluation

Run from the project root

```powershell
.\.venv\Scripts\python.exe -m evals.run --mode local
```

The script creates an isolated PostgreSQL schema, seeds the dataset, starts a temporary FastAPI/MCP server, and runs all 40 requests through the production LangGraph runner and real authenticated MCP tools. Each request receives a fresh account and profile. The schema and server are cleaned up afterward. The database role needs permission to create schemas.

Reports are written to `evals/results/report.json` and `report.md`. Use `--output-dir PATH` to choose another directory.

For Gemini, set `GEMINI_API_KEY` or `GOOGLE_API_KEY` locally in `.env` and run

```powershell
.\.venv\Scripts\python.exe -m evals.run --mode gemini --output-dir evals/results-gemini
```

The default model is `gemini-3.5-flash-lite`. Override it with `--model MODEL_ID`. This sends requests and limited conversation context to Google and may incur charges. To estimate cost, pass the current input and output rates with `--input-usd-per-million` and `--output-usd-per-million`. Without rates or usage metadata, cost is unknown.

For an explicitly enabled OpenAI planner run, set `OPENAI_API_KEY` locally and run

```powershell
.\.venv\Scripts\python.exe -m evals.run --mode openai --model YOUR_MODEL --input-usd-per-million INPUT_RATE --output-usd-per-million OUTPUT_RATE
```

OpenAI mode sends the dataset requests and limited conversation context to the configured model. Supply current model rates in USD per million tokens. Cost is estimated from reported input/output tokens at those flat rates. Cached-token discounts, infrastructure and taxes are excluded. Missing usage or rates make cost unknown.

## Scoring

The evaluator uses the same policy for every case. It simulates a yes only after Genie presents a preview, up to two confirmations. It checks the dataset expectations, observed dish and cart constraints, requested quantities where explicit, and confirmation timing. Named food relevance uses a conservative lexical check against dish and restaurant labels. This cannot fully assess semantic relevance, refusals, or unobserved behavior.

Constraint violations count distinct rules per task over MCP-returned candidates, carts and orders. Blocked tool calls are counted separately. A zero violation count with few tool calls is weak evidence of safety. Latency includes all chat turns and MCP connections, and excludes account setup and server startup. Tool calls include failed attempts.
