import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import time

import httpx
import pytest

from test_commerce import commerce

ROOT = Path(__file__).resolve().parent.parent
pytestmark = pytest.mark.skipif(os.environ.get("RUN_WEB_E2E") != "1", reason="Requires a built Next.js app")


def free_port():
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def test_next_gateway_and_stream(commerce):
    _, database_url = commerce
    api_port, web_port = free_port(), free_port()
    api_url, web_url = f"http://127.0.0.1:{api_port}", f"http://127.0.0.1:{web_port}"
    flags = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0
    env = {**os.environ, "DATABASE_URL": database_url, "MCP_BASE_URL": api_url,
           "BACKEND_URL": api_url, "GENIE_USE_LLM": "0"}
    processes = []
    try:
        for command, cwd in [
            ([sys.executable, "-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", str(api_port)], ROOT),
            (["node", "node_modules/next/dist/bin/next", "start", "--hostname", "127.0.0.1", "--port", str(web_port)], ROOT / "frontend"),
        ]:
            processes.append(subprocess.Popen(command, cwd=cwd, env=env, stdout=subprocess.DEVNULL,
                                              stderr=subprocess.DEVNULL, creationflags=flags))
        with httpx.Client(base_url=web_url, timeout=45) as alice, httpx.Client(base_url=web_url, timeout=45) as bob:
            for _ in range(200):
                assert all(p.poll() is None for p in processes), "A server stopped during startup"
                try:
                    if alice.get("/").status_code == 200 and httpx.get(api_url + "/docs", timeout=2).status_code == 200:
                        break
                except httpx.TransportError:
                    pass
                time.sleep(0.2)
            else:
                raise AssertionError("Web server did not start")
            assert "Twiggy Genie" in alice.get("/").text
            gateway = "/api/gateway"
            assert alice.get(gateway + "/api/profile").status_code == 401
            for client, email in [(alice, "web-alice@example.com"), (bob, "web-bob@example.com")]:
                response = client.post(gateway + "/api/auth/signup",
                                       json={"email": email, "password": "test-password-123"})
                assert response.status_code == 201
                assert "HttpOnly" in response.headers["set-cookie"]
                assert "access_token" not in response.json()
            assert alice.patch(gateway + "/api/profile", json={"diet": "veg", "budget": 1000}).status_code == 200
            assert bob.get(gateway + "/api/profile").json()["diet"] == "unspecified"
            with alice.stream("POST", gateway + "/api/genie/chat/stream",
                              json={"message": "add D0001"}) as response:
                assert response.status_code == 200
                assert "text/event-stream" in response.headers["content-type"]
                frames = "".join(response.iter_text())
            events = [(f.split("\n")[0][7:], json.loads(f.split("\n")[1][6:]))
                      for f in frames.split("\n\n") if f.startswith("event: ")]
            assert {"thread", "tool", "cart", "delta", "done"} <= {kind for kind, _ in events}
            assert alice.get(gateway + "/api/cart").json()["total"] == 343
            assert bob.get(gateway + "/api/cart").json()["items"] == []
            assert alice.put(gateway + "/api/cart/items/D0001", json={"quantity": 2}).json()["total"] == 686
            assert alice.post(gateway + "/session/logout").status_code == 200
            assert alice.get(gateway + "/api/profile").status_code == 401
            assert alice.post(gateway + "/api/auth/login",
                              json={"email": "web-alice@example.com", "password": "test-password-123"}).status_code == 200
    finally:
        for process in reversed(processes):
            process.terminate()
            process.wait(timeout=15)
