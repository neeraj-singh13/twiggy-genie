# Architecture

## Components

```mermaid
flowchart LR
    U[Browser] --> P[Next.js gateway]
    P --> A[FastAPI]
    A --> C[Commerce services]
    A --> G[LangGraph Genie]
    G --> L[Gemini planner or local parser]
    G --> M[Authenticated MCP client]
    M --> S[FastMCP /mcp]
    S --> C
    C --> D[(PostgreSQL)]
    A --> D
    S --> D
```

The browser uses the Next.js gateway for API requests. The gateway stores the login token in an HTTP-only, SameSite cookie and forwards it as a bearer token. Production deployment enables the Secure flag and checks the configured public origin for mutations. The gateway streams chat events to the browser.

FastAPI handles signup, login, profiles, commerce and Genie endpoints. Passwords use salted scrypt hashes. Random bearer tokens are stored as SHA-256 hashes with a user, scope and expiry. Evaluation tokens have read-only access and expire after one hour.

## Commerce and MCP

The REST routes and all eight MCP tools call the shared functions in `app/commerce.py`. MCP uses Streamable HTTP at `/mcp` and validates bearer tokens against PostgreSQL. The tool schemas are typed in `app/mcp_server.py`. User identity comes from the token and scopes all cart and order operations.

Search applies the profile city, diet, allergens and budget along with requested filters. ETA combines preparation time with estimated travel time from the profile coordinates at 25 km/h. The default coordinates are the selected city centre. A cart contains dishes from one restaurant. Checkout checks availability, location, diet, allergens and budget again.

Preview issues an expiring, user-bound confirmation ID tied to the cart revision. Cart changes invalidate it. Totals above ₹2,000 require a second confirmation ID. Checkout consumes the applicable ID and uses a request UUID for idempotency. Order status advancement and cancellation are simulated.

Chat exclusions for the seven supported allergen tags accumulate in the current thread. Genie calls `view_cart(apply_exclusions=...)` to attach new exclusions to the user's shared cart before selection. This option requires write access. The default `view_cart()` remains read-only. The separate transaction locks the cart and increments its revision on change, so an older preview in another chat becomes invalid even if a subsequent edit fails.

Commerce combines cart exclusions with the saved profile for filtering and validation. Genie also checks direct dish IDs through filtered search and passes exclusions to cart edits, preview and confirmation. Clearing the cart, removing the last item or completing checkout clears the cart exclusions. The same thread retains its exclusions for later requests. The saved profile stays unchanged. Filtering relies on the dataset's allergen labels.

## Genie

The graph interprets a message with Gemini structured output or the local parser. It uses MCP for commerce operations and preserves conversation state by authenticated user and thread. Clear meal requests can search, add a selection and preview. Ambiguity leads to a question. The agent checks explicit limits at selection time and the commerce service validates the stored profile at checkout.

Genie resolves named restaurants against the user's available restaurants. If a venue is ambiguous or a dish is unavailable under the user's constraints, Genie asks before making a substitution.

The graph permits `place_order` only after a standalone yes in a later turn than the preview. High-value orders require another later yes. Restaurant names and descriptions are treated as untrusted data. The model cannot authorize checkout.

The current checkpointer and per-thread locks live in API memory. Run one API worker and one replica. Restarts discard chat state, while carts and orders remain in PostgreSQL. Scaling requires a shared checkpointer and distributed locking.

## Streaming and evaluation

The voice endpoint transcribes audio and independently extracts constraints with Gemini. The second pass uses the original speed for Hindi and English, and slower playback for code-switched speech. When both readings omit a diet in mixed mode, it checks once at a slightly faster rate. The reconciler only adds normalized fields to the editable English draft. It rejects conflicting recognized diets or numeric caps and unrecognized exclusion labels. This is a speech aid and cannot guarantee detection of every restriction. Normal cart and confirmation rules still apply.

Group ordering extends the existing MCP `add_to_cart` tool with `mode=group`. The structured group form bypasses model extraction. Natural-language group requests use the planner. A transaction locks the user's empty cart and combines the diners' exclusions with the shared cart restrictions. The optimizer groups dishes by venue and base dish name, then tracks the cheapest assignment for each subset of diners. It supports two to six diners. Each guest gets one dish. The saved profile applies to everyone. Cart validation checks the assigned IDs, quantities, per-diner diets, total cap and active exclusions again before checkout. The cart stores the assignment until checkout or clearing.

The SSE stream includes `safety` events derived from tool success or rejection. A description pattern check adds a warning independently of the planner. `POST /api/genie/transcribe` accepts authenticated, size-limited mono PCM WAV input. It calls Gemini without commerce tools or conversation history. The browser presents an editable draft, and only a submitted message goes through LangGraph. No audio is persisted by the application.

`POST /api/genie/chat/stream` emits server-sent events for thread IDs, tool activity, cart updates, response chunks and completion or errors. Tokens and confirmation IDs are omitted from displayed tool activity.

The evaluator creates an isolated PostgreSQL schema and temporary API instance, seeds the dataset, and runs each intent with a fresh user. It simulates yes only after a preview. Reports capture success, observed constraint violations, tool calls, latency, token usage and estimated cost when rates are supplied. Evaluation measures observed behavior and has limited lexical relevance checks. It does not prove safety for every possible conversation.

## Deployment boundary

Compose runs PostgreSQL, one API instance, Next.js and Caddy. Caddy terminates HTTPS and exposes the web app. The API is bound to the host loopback interface for local administration and SSH-tunneled Inspector access. PostgreSQL has no published host port. Secrets enter the backend through environment variables and are excluded from Docker build contexts.
