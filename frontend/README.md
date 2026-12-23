# Twiggy Genie web app

The Next.js app provides account access, profile settings, streaming Genie chat, tool activity, and a live cart.

Start the FastAPI server from the project root

```powershell
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

Then start Next.js in another terminal

```powershell
cd frontend
pnpm install
pnpm dev
```

Open http://localhost:3000. The gateway defaults to `http://127.0.0.1:8000`. Set `BACKEND_URL` in `frontend/.env.local` to change it. Configure `MCP_BASE_URL` on the backend if its address changes.

The gateway stores the login token in an HTTP-only, SameSite cookie. Use HTTPS in deployment. The cart updates from streamed tool results and polls every ten seconds for changes from other clients.

## Checks

```powershell
pnpm typecheck
pnpm test
pnpm build
```

The backend streaming endpoint is `POST /api/genie/chat/stream`. Events include `thread`, `tool`, `cart`, `delta`, `done`, and `error`. Confirmation IDs and bearer tokens are omitted from tool activity.
