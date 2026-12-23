# HTTPS deployment

## Local Docker smoke test

On Windows, install [Docker Desktop](https://docs.docker.com/desktop/setup/install/windows-install/) with the WSL 2 backend and start it in Linux containers mode. The local smoke stack uses disposable data, the local planner and loopback ports 13000 and 18000.

From the project root in PowerShell

```powershell
docker version
docker compose version
if (!(Test-Path .env.smoke)) { Copy-Item deploy/smoke.env.example .env.smoke }
$project = "twiggy-smoke-" + [guid]::NewGuid().ToString("N")
$composeArgs = @("--env-file", ".env.smoke", "-p", $project, "-f", "compose.yaml", "-f", "compose.smoke.yaml")
docker compose @composeArgs config --quiet
docker compose @composeArgs build
docker compose @composeArgs up -d db
docker compose @composeArgs run --rm backend python seed.py
docker compose @composeArgs up -d
docker compose @composeArgs ps
```

Stop if a command fails and inspect `docker compose @composeArgs logs --tail=100`. After startup, verify the web app, database and order flow

```powershell
Invoke-WebRequest http://127.0.0.1:13000 -UseBasicParsing | Select-Object StatusCode
docker compose @composeArgs exec db psql -U twiggy -d twiggy -c "SELECT count(*) FROM restaurants; SELECT count(*) FROM dishes;"
$base = "http://127.0.0.1:18000"
$login = Invoke-RestMethod -Method Post -Uri "$base/api/auth/signup" -ContentType application/json -Body (@{email="smoke-$([guid]::NewGuid())@example.com"; password=[guid]::NewGuid().ToString()} | ConvertTo-Json)
$headers = @{Authorization="Bearer $($login.access_token)"}
$add = Invoke-RestMethod -Method Post -Uri "$base/api/genie/chat" -Headers $headers -ContentType application/json -Body (@{message="add D0001"} | ConvertTo-Json)
$preview = Invoke-RestMethod -Method Post -Uri "$base/api/genie/chat" -Headers $headers -ContentType application/json -Body (@{message="preview order"; thread_id=$add.thread_id} | ConvertTo-Json)
$preview.awaiting_confirmation
```

Expect HTTP 200, 120 restaurants, 3,000 dishes and `True` for the preview. The smoke stack omits Caddy and uses a local planner. Verify the HTTPS proxy and Gemini separately with the production configuration below.

With the local Python test dependencies installed, run this additional check against the running smoke stack. It creates a disposable account through Next.js, streams chat through MCP, and verifies that a ₹2,058 simulated order needs two confirmations and clears the cart.

```powershell
$env:RUN_DOCKER_SMOKE = "1"
try {
    .\.venv\Scripts\python.exe -m pytest tests/test_docker_smoke.py -q
} finally {
    Remove-Item Env:RUN_DOCKER_SMOKE
}
```

When finished, remove only this uniquely named disposable stack and its volumes

```powershell
docker compose @composeArgs down --volumes
```

## Production HTTPS

This deployment targets a single Ubuntu server with Docker Engine and Compose v2. It runs one backend worker, PostgreSQL, Next.js and Caddy. Use a dedicated host or ensure ports 80, 443 and loopback 8000 are free.

## 1. Prepare the host

Point a DNS A record for your domain to the server's public IPv4 address. Add an AAAA record only when IPv6 reaches the server. Allow inbound TCP 80 and 443 and your SSH port in the host and cloud firewalls. Caddy obtains and renews certificates automatically when DNS and connectivity are correct.

Install Docker Engine and the Compose plugin using the [official Ubuntu instructions](https://docs.docker.com/engine/install/ubuntu/). Verify them on the server

```bash
sudo docker version
sudo docker compose version
```

Copy the project to the server using your private repository or a secure file transfer. The directory must contain `compose.yaml`, `deploy/`, `app/`, `frontend/` and the dataset files. Do not transfer the development `.env` or local database directory.

## 2. Configure secrets

From the project root, run

```bash
umask 077
cp deploy/env.example .env.deploy
chmod 600 .env.deploy
openssl rand -hex 32
nano .env.deploy
```

Set `DOMAIN` to your DNS name without a scheme or slash. Paste the generated hexadecimal password into `POSTGRES_PASSWORD` and your Gemini key into `GEMINI_API_KEY`. Set `GENIE_MODEL` to a model available to your key. The file is ignored by Git and Docker. Keep backups of secrets in a secure store.

## 3. Build, initialize and start

Run these commands from the project root

```bash
sudo docker compose --env-file .env.deploy config --quiet
sudo docker compose --env-file .env.deploy build
sudo docker compose --env-file .env.deploy up -d db
sudo docker compose --env-file .env.deploy run --rm backend python seed.py
sudo docker compose --env-file .env.deploy up -d
sudo docker compose --env-file .env.deploy ps
```

The seed command applies the schema and verifies 120 restaurants and 3,000 dishes. It preserves IDs and aborts if extra dataset IDs exist. It updates matching dataset rows, so review changes before reseeding an existing production database.

## 4. Verify

Replace the domain below with your own

```bash
curl -I https://genie.example.com
sudo docker compose --env-file .env.deploy logs --tail=100 backend frontend proxy
sudo docker compose --env-file .env.deploy exec db psql -U twiggy -d twiggy -c "SELECT count(*) FROM restaurants; SELECT count(*) FROM dishes;"
```

Open the HTTPS site, sign up, update the profile, search, add a dish and request a preview. A later yes confirms the order. Orders above ₹2,000 require a second yes. Check the cart and order history. Logs may contain operational details, so restrict access.

The backend is available on the server at `127.0.0.1:8000`. For MCP Inspector from your computer, create an SSH tunnel

```bash
ssh -N -L 8000:127.0.0.1:8000 user@genie.example.com
```

Then use the local signup or login and Inspector instructions in the README. The public web app is served through Caddy. PostgreSQL and the raw MCP endpoint have no public port.

## 5. Back up and update

Create a database dump in a private directory

```bash
umask 077
mkdir -p backups
sudo docker compose --env-file .env.deploy exec -T db pg_dump -U twiggy -d twiggy -Fc > "backups/twiggy-$(date -u +%Y%m%dT%H%M%SZ).dump"
```

Store backups off-host and test restores in a separate database. Backups contain user data. Exclude them from source control.

Before updating, take a backup and review schema changes. After fetching the new source, run

```bash
sudo docker compose --env-file .env.deploy build
sudo docker compose --env-file .env.deploy run --rm backend python migrate.py
sudo docker compose --env-file .env.deploy up -d
sudo docker compose --env-file .env.deploy ps
```

The schema script creates missing objects. Review any required migrations for existing columns before deploying. Restarting the backend clears in-memory chat threads. For a planned shutdown use `sudo docker compose --env-file .env.deploy down`. Avoid `down -v` because it deletes the database volume.
