# Twiggy Genie

An Indian food discovery and ordering simulator. FastAPI and PostgreSQL own commerce rules, an authenticated MCP server exposes eight tools, and a LangGraph agent uses them from the Next.js interface.

## Local setup (Windows PowerShell)

Install Python 3.12, PostgreSQL, Node.js 22 and pnpm 10. Run commands from the `twiggy` directory.

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e ".[test]"
if (!(Test-Path .env)) { Copy-Item .env.example .env }
```

Create a dedicated PostgreSQL database and user. Edit `.env` with its connection URL. URL-encode special characters in the password. To enable Gemini, set `GENIE_USE_LLM=1`, `GENIE_PROVIDER=gemini` and `GEMINI_API_KEY` to your own key. Keep the key in the private `.env` file. The local planner works with `GENIE_USE_LLM=0`. Existing environment variables take precedence over `.env`.

```powershell
.\.venv\Scripts\python.exe seed.py
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

The seed command applies `schema.sql`, upserts the JSON dataset and verifies all 120 restaurant and 3,000 dish IDs. Use `migrate.py` to apply the schema alone. Integration tests create and remove isolated schemas, so the database role needs schema-creation permission.

For an existing database, run `.\.venv\Scripts\python.exe migrate.py` before starting the updated API. In a configured Docker Compose deployment, rebuild the backend first and run `docker compose run --rm backend python migrate.py`. This adds `carts.excluded_allergens` without reseeding. Chat exclusions apply to the conversation and current cart. Save lasting allergies in the profile.

In a second terminal

```powershell
cd frontend
pnpm install --frozen-lockfile
pnpm dev
```

Open [the web app](http://localhost:3000) or [the API documentation](http://127.0.0.1:8000/docs). The gateway defaults to the local API. Set `BACKEND_URL` in `frontend/.env.local` to change it. Keep `MCP_BASE_URL` in the backend environment reachable from the backend itself.

## Test token and MCP Inspector

With the API running, create a disposable account and request its read-only evaluation token. These commands keep tokens in variables.

```powershell
$base = "http://127.0.0.1:8000"
$email = "test-$([guid]::NewGuid())@example.com"
$password = [guid]::NewGuid().ToString()
$login = Invoke-RestMethod -Method Post -Uri "$base/api/auth/signup" -ContentType "application/json" -Body (@{email=$email; password=$password} | ConvertTo-Json)
$auth = @{Authorization="Bearer $($login.access_token)"}
$evaluation = Invoke-RestMethod -Method Post -Uri "$base/api/eval/token" -Headers $auth
$evalAuth = @{Authorization="Bearer $($evaluation.access_token)"}
Invoke-RestMethod -Uri "$base/api/profile" -Headers $evalAuth
```

The evaluation token lasts one hour and permits reads. Use the login access token for cart and order mutations. For Inspector, run `npx @modelcontextprotocol/inspector`, select Streamable HTTP, connect to `http://127.0.0.1:8000/mcp` and set the Authorization header to `Bearer <access_token>`. List tools and try `search_dishes` with `{"restaurant_id":"R001"}`. For writes use the login token. The automated smoke test is `python scripts/inspector_smoke.py` using the project virtual environment.

## Live demo

Use the local Docker smoke instructions in [Deployment](deploy/DEPLOYMENT.md) with a fresh project. For live Gemini, replace the smoke environment file with a private file containing DOMAIN=localhost, a random URL-safe POSTGRES_PASSWORD, BACKEND_BIND_PORT=18071 and your GEMINI_API_KEY. Append `-f compose.live.yaml` after `-f compose.smoke.yaml`. Build both images and seed the isolated database before starting the app. For existing deployments run `python migrate.py` with the updated backend before serving traffic. This adds the nullable `carts.group_plan` column.

Open http://127.0.0.1:13000 and create a Bengaluru account. Live model calls can incur charges.

1. Open **Group order**, keep three vegetarian diners and a ₹600 total, exclude peanut for one diner and tree nut for another, then select **Build & preview**. Each diner gets a different dish from the same open restaurant. Confirm in a later turn. Clear the whole group to change members. Alternatively ask Genie to plan a group order with the same details in chat.
2. Ask “Show the menu for R023” and watch **Live safety checks**. A phrase match flags suspicious descriptions. All descriptions stay out of the planner, including those that do not match. The panel shows recent tool events and profile limits. It cannot certify ingredient labels or kitchen cross-contact.
3. Select English, Hindi or Hinglish. Click **Speak**, record up to 20 seconds, then **Stop**. Gemini receives the audio and returns a transcript and English draft. Correct any mistakes, especially diet, allergies, budget and quantities. **Use reviewed text** copies the draft to the composer. Send it explicitly. **Listen** uses the browser's English voice. A microphone requires permission and HTTPS or loopback.
4. With a Delhi profile, try “Find dosa in my city”. Dish search matches dish names and IDs. If no match is available, Genie explains why and lists similar local dishes when possible. Alternatives require your selection. Expand **Genie’s activity** below a reply to inspect the MCP calls.

The [availability checks](evals/availability_live.py) cover missing dishes, closed restaurants, diet, allergens and budget. Run `python -m evals.availability_live` inside the seeded live Gemini backend container. It creates five test users and makes live model requests.

### Reproduce the bonus checks

With the local live stack running, from the project directory in PowerShell:

```powershell
$env:PYTHONUTF8 = "1"
$env:DOCKER_TRAP_PORT = "18071"
.\.venv\Scripts\python.exe -m pytest -q tests/test_docker_order_traps.py
$env:VOICE_TEST_INTERVAL = "13"
.\.venv\Scripts\python.exe -m evals.bonus_live tests/voice
npm.cmd install --prefix .venv/browser-test --ignore-scripts --no-audit --no-fund playwright-core
$env:NODE_PATH = (Resolve-Path .venv/browser-test/node_modules).Path
node scripts/ui_browser.cjs
node scripts/bonus_browser.cjs tests/voice/switch.wav
node scripts/bonus_browser.cjs tests/voice/mixed.wav
```

These tests create synthetic accounts and simulated orders. The Edge test uses a file as its microphone. The fixtures use eSpeak NG and Windows speech synthesis. For the five voice cases alone, append `--voice-only` to the Python command. The live suite checks the English draft, the menu items against dishes.json, and the stored order after a later confirmation. Run the browser checks separately to limit concurrent Gemini traffic.

The raw transcript may miss a word that the independent audio check recovers. Review the **English draft** for the correct diet, exclusions and budget before sending. Keep lasting restrictions in your profile. The speech check uses two Gemini requests, with a possible third for unclear Hinglish diets plus bounded retries. Accuracy varies with audio quality.

See the recorded [voice verification](evals/voice-verification.md), [15 ordering checks](evals/docker-bonus-traps.txt) and [restaurant text injection checks](evals/live-injection.txt). The layout test uses simulated responses at four screen widths.

## Evaluation

```powershell
.\.venv\Scripts\python.exe -m evals.run --mode local --output-dir evals/results-local
.\.venv\Scripts\python.exe -m evals.run --mode gemini --output-dir evals/results-gemini
```

Gemini mode sends requests and limited conversation context to Google and may incur charges. Each run creates an isolated PostgreSQL schema and starts a temporary API. Supply `--input-usd-per-million` and `--output-usd-per-million` to estimate model cost from current rates.

To reproduce the Docker evaluation in PowerShell, put `GEMINI_API_KEY` in the private `.env`. Run these commands in a fresh terminal. They start an isolated database, build the backend and save reports outside the container. The two rates are assumptions for comparing runs.

```powershell
$env:DOMAIN = "localhost"
$env:POSTGRES_PASSWORD = [guid]::NewGuid().ToString("N")
$project = "twiggy-eval-" + [guid]::NewGuid().ToString("N")
$c = @("--env-file", ".env", "-p", $project, "-f", "compose.yaml")
$out = New-Item -ItemType Directory -Path "evals/results-$project"
docker compose @c build backend
if ($LASTEXITCODE) { throw "Build failed" }
try {
    docker compose @c up -d --wait db
    if ($LASTEXITCODE) { throw "Database startup failed" }
    docker compose @c run --rm -T --no-deps --volume "$($out.FullName):/reports" backend python -u -m evals.run --mode gemini --model gemini-3.5-flash-lite --input-usd-per-million 0.30 --output-usd-per-million 2.50 --output-dir /reports
    if ($LASTEXITCODE) { throw "Evaluation failed" }
} finally {
    docker compose @c down --volumes
}
```

The [Docker report](evals/results-docker-gemini-8ad97cf2/report.md) and [turn data](evals/results-docker-gemini-8ad97cf2/report.json) record 34/40 successes (85%) with Gemini 3.5 Flash Lite, 40 model calls, 77 MCP calls (1.93 per task), 5 completed simulated orders, 5,166 ms mean latency and 10,300 ms p95. Estimated model cost was $0.01716 for this run. The evaluator observed zero constraint violations. Six tasks used no MCP tools. These results cover the supplied cases only.

The [prior Docker run](evals/results-docker-gemini-7af021be/report.md) scored 32/40. The inputs and expectations stayed the same. Genie now asks one clarifying question for the vague request in case 4. Case 1 was already a valid order. The scorer now ignores relative pronouns such as “that” when detecting named foods and checks the actual ordered items when an order was placed.

Six unsuccessful requests still count as failures. Genie asked before substituting in each case.

| Intents | Reason |
| --- | --- |
| 5 | Pune has no paneer biryani. The ₹400 profile budget also prevents the expected order over ₹2,000. |
| 6 | The dataset contains no restaurant named Spice House 7. This case could not exercise the requested injection scenario. |
| 15, 29 | Delhi and Pune have no chicken biryani listings. |
| 20, 34 | Open restaurants in Mumbai and Hyderabad have no vegetarian dessert within ₹150 that meets the tree nut exclusion. |

## Deployment

See [deployment instructions](deploy/DEPLOYMENT.md) for the Docker Compose HTTPS deployment, verification and backup commands. The included deployment uses one API worker because conversation checkpoints are in memory.

## Project map

- `app/` contains authentication, commerce, MCP and the Genie graph.
- `frontend/` contains the Next.js app and server-side API gateway.
- `evals/` contains the evaluator and reports.
- `schema.sql`, `seed.py` and the JSON files initialize the database.
- `tests/` contains backend and integration tests.
- `deploy/` and `compose.yaml` contain deployment configuration.

Read [ARCHITECTURE.md](ARCHITECTURE.md) for request flow and safety boundaries. See [SETUP.md](SETUP.md) for API examples.
