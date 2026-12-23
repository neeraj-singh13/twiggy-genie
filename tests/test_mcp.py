from uuid import uuid4

from fastapi.testclient import TestClient

from app.main import app
from test_commerce import commerce, signup


def rpc(client, headers, method, params=None):
    return client.post("/mcp", headers={
        **headers, "Accept": "application/json, text/event-stream",
        "Mcp-Protocol-Version": "2025-03-26",
    }, json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params or {}})


def call(client, headers, name, arguments=None):
    response = rpc(client, headers, "tools/call", {"name": name, "arguments": arguments or {}})
    assert response.status_code == 200, response.text
    return response.json()["result"]


def data(result):
    assert not result.get("isError"), result
    if "structuredContent" in result:
        return result["structuredContent"]
    import json
    return json.loads(result["content"][0]["text"])


def test_streamable_http_tools_auth_and_safety(commerce, monkeypatch):
    api, url = commerce
    monkeypatch.setenv("DATABASE_URL", url)
    alice = signup(api, "mcp-alice@example.com")
    bob = signup(api, "mcp-bob@example.com")
    eval_response = api.post("/api/eval/token", headers=alice)
    evaluator = {"Authorization": "Bearer " + eval_response.json()["access_token"]}
    with TestClient(app, base_url="http://127.0.0.1:8000") as client:
        assert rpc(client, {}, "tools/list").status_code == 401
        assert rpc(client, {"Authorization": "Bearer invalid"}, "tools/list").status_code == 401
        init = rpc(client, alice, "initialize", {
            "protocolVersion": "2025-03-26", "capabilities": {},
            "clientInfo": {"name": "test", "version": "1"},
        })
        assert init.status_code == 200
        tools = rpc(client, alice, "tools/list").json()["result"]["tools"]
        assert {t["name"] for t in tools} == {
            "search_restaurants", "search_dishes", "get_menu", "add_to_cart",
            "view_cart", "remove_from_cart", "preview_order", "place_order",
        }
        assert all(t.get("inputSchema") and t.get("outputSchema") for t in tools)
        assert data(call(client, alice, "search_restaurants", {"q": "Chaat Hub"}))["total"] >= 1
        dishes = data(call(client, alice, "search_dishes", {"restaurant_id": "R001"}))
        assert dishes["total"] == 25
        spicy = data(call(client, alice, "search_dishes", {"restaurant_id": "R001", "min_spice_level": 4}))
        assert all(d["spice_level"] >= 4 for d in spicy["results"])
        assert call(client, alice, "search_dishes", {"min_spice_level": 6}).get("isError")
        assert data(call(client, alice, "get_menu", {"restaurant_id": "R001"}))["restaurant"]["id"] == "R001"
        assert data(call(client, alice, "add_to_cart", {"dish_id": "D0001", "quantity": 6}))["total"] == 2058
        assert data(call(client, bob, "view_cart"))["items"] == []
        assert call(client, evaluator, "add_to_cart", {"dish_id": "D0001"}).get("isError")
        assert data(call(client, evaluator, "view_cart"))["total"] == 2058
        preview = data(call(client, alice, "preview_order"))
        assert preview["requires_second_confirmation"]
        token = preview["confirmation_id"]
        args = {"confirmation_id": token, "confirmed": True, "request_id": str(uuid4())}
        assert call(client, alice, "place_order", args).get("isError")
        assert call(client, bob, "place_order", args).get("isError")
        second = data(call(client, alice, "preview_order", {"confirmation_id": token, "confirmed": True}))
        args["confirmation_id"] = second["confirmation_id"]
        order = data(call(client, alice, "place_order", args))
        assert order["total"] == 2058 and order["status"] == "confirmed"
        assert call(client, alice, "place_order", args).get("isError")
        data(call(client, alice, "add_to_cart", {"dish_id": "D0001"}))
        assert data(call(client, alice, "remove_from_cart", {"dish_id": "D0001"}))["items"] == []
