"""Opt-in HTTP checks for the disposable compose.smoke.yaml deployment."""

import json
import os
from uuid import uuid4

import httpx
import pytest


@pytest.mark.skipif(os.getenv("RUN_DOCKER_SMOKE") != "1", reason="Requires the local Compose smoke stack")
def test_docker_gateway_order_flow():
    origin = "http://127.0.0.1:13000"
    gateway = "/api/gateway/api"
    with httpx.Client(base_url=origin, headers={"Origin": origin}, timeout=45, trust_env=False) as web:
        assert "Twiggy Genie" in web.get("/").raise_for_status().text
        assert web.get(gateway + "/profile").status_code == 401
        login = web.post(gateway + "/auth/signup", json={
            "email": f"smoke-{uuid4().hex}@example.com", "password": uuid4().hex,
        })
        assert login.status_code == 201
        assert "HttpOnly" in login.headers["set-cookie"] and "access_token" not in login.json()
        thread = str(uuid4())

        def chat(message):
            response = web.post(gateway + "/genie/chat/stream", json={"message": message, "thread_id": thread})
            response.raise_for_status()
            assert response.headers["content-type"].startswith("text/event-stream")
            events = [(lines[0][7:], json.loads(lines[1][6:]))
                      for frame in response.text.split("\n\n") if frame.startswith("event: ")
                      for lines in [frame.splitlines()]]
            assert events[0] == ("thread", {"thread_id": thread})
            assert events[-1][0] == "done" and "confirmation_id" not in response.text
            tools = [d["name"] for event, d in events if event == "tool" and d["status"] == "done"]
            return events[-1][1]["awaiting_confirmation"], tools

        assert chat("add 6 D0001") == (False, ["add_to_cart"])
        assert web.get(gateway + "/cart").raise_for_status().json()["total"] == 2058
        assert chat("preview order") == (True, ["view_cart", "preview_order"])
        assert chat("yes") == (True, ["preview_order"])
        assert web.get(gateway + "/orders").raise_for_status().json() == []
        assert chat("yes") == (False, ["place_order"])
        orders = web.get(gateway + "/orders").raise_for_status().json()
        assert len(orders) == 1 and orders[0]["total"] == 2058 and orders[0]["status"] == "confirmed"
        assert web.get(gateway + "/cart").raise_for_status().json()["items"] == []
