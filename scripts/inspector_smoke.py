"""Run Inspector against an isolated temporary database schema and local server."""

import json
import os
from pathlib import Path
import shutil
import socket
import subprocess
import sys
import tempfile
import time
from urllib.error import URLError
from urllib.request import Request, urlopen
from uuid import uuid4

import psycopg
from dotenv import load_dotenv
from psycopg import sql
from psycopg.conninfo import make_conninfo

ROOT = Path(__file__).resolve().parent.parent


def main():
    load_dotenv(ROOT / ".env")
    url = os.environ["DATABASE_URL"]
    npx = shutil.which("npx")
    if not npx:
        raise SystemExit("npx is required")
    schema = "test_inspector_" + uuid4().hex
    test_url = make_conninfo(url, options=f"-csearch_path={schema}")
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    base = f"http://127.0.0.1:{port}"
    flags = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0
    with psycopg.connect(url, autocommit=True) as admin, tempfile.TemporaryDirectory() as temp:
        admin.execute(sql.SQL("CREATE SCHEMA {}").format(sql.Identifier(schema)))
        server = None
        try:
            with psycopg.connect(test_url) as conn:
                conn.execute((ROOT / "schema.sql").read_text(encoding="utf-8"))
            env = {**os.environ, "DATABASE_URL": test_url, "MCP_BASE_URL": base,
                   "MCP_CATALOG_PATH": str(Path(temp) / "catalog.json"),
                   "MCP_STORAGE_DIR": temp}
            server = subprocess.Popen(
                [sys.executable, "-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", str(port)],
                cwd=ROOT, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, creationflags=flags,
            )
            for _ in range(100):
                if server.poll() is not None:
                    raise RuntimeError("API server stopped during startup")
                try:
                    with urlopen(base + "/docs", timeout=1):
                        break
                except (URLError, TimeoutError):
                    time.sleep(0.2)
            else:
                raise RuntimeError("API server did not start")
            request = Request(base + "/api/auth/signup", method="POST",
                              data=json.dumps({"email": "inspector@example.com", "password": uuid4().hex}).encode(),
                              headers={"Content-Type": "application/json"})
            with urlopen(request, timeout=10) as response:
                token = json.load(response)["access_token"]
            common = [npx, "--yes", "@modelcontextprotocol/inspector", "--cli",
                      "--server-url", base + "/mcp", "--transport", "http",
                      "--header", "Authorization: Bearer " + token]
            for method, extra, expected in [
                ("tools/list", [], "search_dishes"),
                ("tools/call", ["--tool-name", "view_cart"], "items"),
            ]:
                result = subprocess.run(common + ["--method", method, "--format", "json"] + extra,
                                        cwd=ROOT, env=env, capture_output=True, text=True, timeout=120,
                                        creationflags=flags)
                if result.returncode or expected not in result.stdout:
                    raise RuntimeError(f"Inspector {method} failed (exit {result.returncode})")
                print(f"Inspector {method}: passed")
        finally:
            if server:
                server.terminate()
                server.wait(timeout=15)
            admin.execute(sql.SQL("DROP SCHEMA {} CASCADE").format(sql.Identifier(schema)))


if __name__ == "__main__":
    main()
