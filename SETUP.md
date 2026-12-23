# Database setup

Use Python 3.11 or newer and a PostgreSQL database. Copy `.env.example` to `.env` and set `DATABASE_URL` to your database connection string. An existing environment variable takes precedence. Keep `.env` private.

```powershell
uv venv --python python .venv
uv pip install --python .venv\Scripts\python.exe -e '.[test]'
.\.venv\Scripts\python.exe seed.py
.\.venv\Scripts\python.exe migrate.py
.\.venv\Scripts\python.exe -m pytest -q
```

`seed.py` applies `schema.sql` and upserts the JSON records in one transaction. It verifies the complete set of IDs and rolls back if the database contains extra IDs. Use a dedicated database. The integration test creates a temporary schema and rolls it back, so the database role needs permission to create schemas.

The local verification instance lives in the ignored `.local-postgres` directory and listens on `127.0.0.1:55432`. To stop it, use the `pg_ctl.exe` under `.local-postgres\node_modules\@embedded-postgres\windows-x64\native\bin` with `-D .local-postgres\data stop`. To start it, use `-D .local-postgres\data -l .local-postgres\postgres.log -o "-h 127.0.0.1 -p 55432" start`. Its data and credentials remain local. For a fresh installation, use your own PostgreSQL server and update `.env`.

The dataset contains spice level 0 as well as 1–5. The schema accepts the full observed range.

## Authentication API

Start the API with `.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload` from the project directory. The OpenAPI interface is at `/docs`.

- `POST /api/auth/signup` accepts `email`, `password` (8–128 characters), and optional `city`. It returns a bearer token.
- `POST /api/auth/login` accepts `email` and `password` and returns a new bearer token.
- `GET /api/profile` reads the authenticated user’s profile.
- `PATCH /api/profile` and `PUT /api/profile` update any supplied fields among `address`, `city`, `diet`, `allergens`, `budget`, `lat`, and `lng`. Budget is in rupees. Diet accepts `veg`, `nonveg`, `jain`, `eggetarian`, or `unspecified`.
- `POST /api/eval/token` requires an access token and returns a one-hour, user-bound evaluation token. It can read the profile and cannot update it or issue tokens.

Pass tokens in the `Authorization: Bearer <token>` header. Access tokens expire after 24 hours. Passwords use salted scrypt hashes and only SHA-256 hashes of random tokens are stored.

New profiles default to Bengaluru unless a city is supplied. Coordinates default to the approximate city centre. Supply both coordinates to set a custom location. Changing the city resets the coordinates and clears the old address unless replacements are supplied. Address text alone does not geocode a location.

## Commerce API

Apply new tables with `migrate.py`. All routes require a bearer token. Mutations require an access token.

- `GET /api/search` searches dishes in the profile city by default. Filters include `q`, `city`, `cuisine`, `restaurant_id`, `diet`, `veg_type`, `jain_friendly`, `spice_level`, `min_price`, `max_price`, `min_rating`, `min_restaurant_rating`, `max_prep_minutes`, `max_eta_minutes`, `max_distance_km`, repeated `exclude_allergens`, `is_open`, and `limit`. Open restaurants are the default. Profile diet, allergens, and budget also apply.
- `GET /api/restaurants/{id}/menu` returns the restaurant and dishes compatible with the profile.
- `GET /api/cart`, `POST /api/cart/items` with `dish_id` and optional `quantity`, `PUT /api/cart/items/{dish_id}` with `quantity`, and `DELETE /api/cart/items/{dish_id}` or `DELETE /api/cart` manage a single-restaurant cart.
- `POST /api/orders/preview` validates the cart and returns its total, a `confirmation_id` valid for five minutes, and `requires_second_confirmation`.
- For totals above ₹2,000, obtain the first explicit confirmation and send `confirmed: true` and the preview ID to `POST /api/orders/confirm`. This returns a second ID. Obtain a second explicit confirmation before submitting.
- `POST /api/orders` requires `confirmed: true`, the applicable `confirmation_id`, and a UUID `request_id`. IDs are single-use and bound to the user and cart revision. Any cart change requires a new preview. Checkout rechecks availability, dietary restrictions, city, and budget.
- `GET /api/orders` and `GET /api/orders/{id}` read the user’s orders. `POST /api/orders/{id}/advance` simulates the next status, from confirmed through preparing and out for delivery to delivered. `POST /api/orders/{id}/cancel` is available while confirmed or preparing.

Use `veg_type` to select the exact dish category. The `diet` filter selects dishes suitable for that diet, so a nonvegetarian diet can include vegetarian dishes.

ETA uses great-circle distance at an assumed 25 km/h plus preparation time. For multiple dishes, the simulator uses the longest preparation time. A search in another city uses that city’s centre, and checkout requires the profile city.

Restaurant names and descriptions are untrusted data. The backend never interprets them as instructions. Any future agent must preserve that boundary and wait for the user’s confirmations.

## MCP Inspector

Start the API with `.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000`.

1. Create an account at `POST /api/auth/signup` or log in at `POST /api/auth/login`. Copy the returned `access_token`.
2. In another terminal run `npx @modelcontextprotocol/inspector`.
3. Open the URL printed by Inspector. Select **Streamable HTTP** and enter `http://127.0.0.1:8000/mcp`.
4. Set the request header `Authorization` to `Bearer <access_token>` in the authentication or custom headers settings. Connect and list tools.
5. Try `search_dishes` with `{"restaurant_id":"R001"}`, then `get_menu` with `{"restaurant_id":"R001"}`.

The eight tools are `search_restaurants`, `search_dishes`, `get_menu`, `add_to_cart`, `view_cart`, `remove_from_cart`, `preview_order`, and `place_order`. Their names are provisional because `brief.md` was unavailable.

For a test order, add a dish, call `preview_order`, and wait for user confirmation. For totals above ₹2,000, call `preview_order` with the first ID and `confirmed: true` to obtain the second ID. After the required confirmation, call `place_order` with that ID, `confirmed: true`, and a fresh UUID `request_id`.

Evaluation tokens from `POST /api/eval/token` can use read-only tools. Write tools require a login token. The server uses the same token database as the API. The local login flow supplies a static bearer token for Inspector.

Run the automated Inspector smoke test with `.\.venv\Scripts\python.exe scripts\inspector_smoke.py`. It creates and removes an isolated PostgreSQL schema and starts a temporary local server. It requires Node.js, npx, and permission to create schemas.

## Genie agent

Start the API on port 8000 as shown above. Genie connects to `MCP_BASE_URL/mcp` using the caller’s bearer token. Send `POST /api/genie/chat` with an access token and a JSON body such as `{"message":"find dosa under 400"}`. Include the returned `thread_id` in each subsequent request.

Try `add D0001`, `make that 2`, and `preview order`. A later message containing only `yes` or `yes please` confirms. Orders above ₹2,000 require another later yes. Editing the cart or sending any other message clears the pending confirmation.

The default local planner handles common commands without an API key. To use Gemini, add the following to the project’s ignored `.env` file, replacing the placeholder with your Google AI Studio key.

```dotenv
GENIE_USE_LLM=1
GENIE_PROVIDER=gemini
GENIE_MODEL=gemini-3.5-flash-lite
GEMINI_API_KEY=your_key_here
```

Restart the API after editing `.env`. Gemini receives user messages and limited conversation context. The model cannot call `place_order`. `GOOGLE_API_KEY` is also accepted and takes precedence if both keys are set. OpenAI remains available with `GENIE_PROVIDER=openai`, `OPENAI_API_KEY` and an OpenAI model ID.

LangGraph checkpoints are in memory and scoped to the authenticated user and thread. They reset on restart. Run one API worker for this configuration. A shared persistent checkpointer and distributed turn locking are needed for multiple workers.

Run `.\.venv\Scripts\python.exe -m pytest tests\test_genie.py tests\test_genie_live.py -q` to test the graph and the live MCP flow. The live test requires the configured PostgreSQL database and schema-creation permission.
