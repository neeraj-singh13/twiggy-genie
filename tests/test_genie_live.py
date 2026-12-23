import os
import json
from pathlib import Path
import socket
import subprocess
import sys
import time

import httpx

from test_commerce import commerce

ROOT = Path(__file__).resolve().parent.parent


def test_genie_over_real_mcp(commerce):
    _, database_url = commerce
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    base = f"http://127.0.0.1:{port}"
    env = {**os.environ, "DATABASE_URL": database_url, "MCP_BASE_URL": base, "GENIE_USE_LLM": "0"}
    flags = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0
    server = subprocess.Popen(
        [sys.executable, "-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", str(port)],
        cwd=ROOT, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, creationflags=flags,
    )
    try:
        with httpx.Client(base_url=base, timeout=30) as client:
            for _ in range(150):
                assert server.poll() is None, "API server stopped during startup"
                try:
                    if client.get("/docs").status_code == 200:
                        break
                except httpx.TransportError:
                    pass
                time.sleep(0.2)
            else:
                raise AssertionError("API server did not start")
            def signup(email):
                response = client.post("/api/auth/signup", json={"email": email, "password": "test-password-123"})
                assert response.status_code == 201
                return {"Authorization": "Bearer " + response.json()["access_token"]}
            alice = signup("live-alice@example.com")
            bob = signup("live-bob@example.com")
            def chat(headers, message, thread=None):
                response = client.post("/api/genie/chat", headers=headers, json={"message": message, "thread_id": thread})
                assert response.status_code == 200, response.text
                return response.json()
            with client.stream("POST", "/api/genie/chat/stream", headers=alice,
                               json={"message": "add 6 D0001"}) as response:
                assert response.status_code == 200
                assert "text/event-stream" in response.headers["content-type"]
                frames = "".join(response.iter_text())
            events = []
            for frame in frames.split("\n\n"):
                if frame.startswith("event: "):
                    kind, data = frame.split("\n", 1)
                    events.append((kind[7:], json.loads(data[6:])))
            assert {"thread", "tool", "cart", "delta", "done"} <= {kind for kind, _ in events}
            assert any(kind == "tool" and data["name"] == "add_to_cart" for kind, data in events)
            start = {"thread_id": next(data["thread_id"] for kind, data in events if kind == "thread"),
                     "message": "".join(data["text"] for kind, data in events if kind == "delta")}
            thread = start["thread_id"]
            assert "Added 6" in start["message"]
            assert "₹1715" in chat(alice, "make that 5", thread)["message"]
            assert "₹2058" in chat(alice, "make that 6", thread)["message"]
            preview = chat(alice, "preview order", thread)
            assert preview["awaiting_confirmation"] and "₹2058" in preview["message"]
            assert not chat(bob, "yes", thread)["awaiting_confirmation"]
            assert client.get("/api/orders", headers=alice).json() == []
            assert chat(alice, "yes", thread)["awaiting_confirmation"]
            assert client.get("/api/orders", headers=alice).json() == []
            assert "confirmed" in chat(alice, "yes", thread)["message"]
            assert len(client.get("/api/orders", headers=alice).json()) == 1
            assert client.get("/api/orders", headers=bob).json() == []
    finally:
        server.terminate()
        server.wait(timeout=15)
