import json
from uuid import uuid4

import httpx
import psycopg

from app.commerce import allowed
from app.group import Group, cheapest
from test_chat_restrictions import account, turn
from test_mcp_rubric import rubric_server


def plan(budget=600):
    return "/group " + json.dumps({"budget": budget, "diners": [
        {"diet": "veg", "allergens": ["peanut"]},
        {"diet": "veg", "allergens": ["tree_nut"]},
        {"diet": "veg", "allergens": []},
    ]})


def test_optimal_assignment_avoids_greedy_dead_end():
    group = Group(budget=300, diners=[{"diet":"eggetarian","allergens":[]},{"diet":"jain","allergens":[]}])
    common = dict(restaurant_id="venue", allergens=[], veg_type="veg", jain_friendly=True)
    rows = [dict(common, id="1", name="Rice", price=90),
            dict(common, id="2", name="Rice (Large)", price=95),
            dict(common, id="3", name="Eggs", price=160, veg_type="egg"),
            dict(common, id="4", name="Bread", price=1, restaurant_id="other")]
    assert cheapest(rows, group, allowed) == (250, ("3", "1"))
    assert cheapest(rows[:2], group, allowed) is None


def test_group_and_guardrails(rubric_server):
    base, url, _, dishes = rubric_server
    with httpx.Client(base_url=base, timeout=45) as api:
        h, thread = account(api), str(uuid4())
        def chat(text):
            return turn(api, h, thread, text)
        def cart():
            return api.get("/api/cart", headers=h).raise_for_status().json()
        assert not chat(plan(1))["awaiting_confirmation"]
        assert not cart()["items"]
        api.patch("/api/profile", headers=h, json={"budget": 100}).raise_for_status()
        assert not chat(plan())["awaiting_confirmation"] and not cart()["items"]
        api.patch("/api/profile", headers=h, json={"budget": None}).raise_for_status()
        assert chat(plan())["awaiting_confirmation"]
        snapshot = cart()
        assert snapshot["total"] <= 600 and len(snapshot["items"]) == 3
        ids = snapshot["group"]["ids"]
        chosen = [d for d in dishes if d["id"] in ids]
        assert len(chosen) == 3 and len({d["restaurant_id"] for d in chosen}) == 1
        assert all(allowed(d,"veg",["peanut","tree_nut"]) for d in chosen)
        path = "/api/cart/items/" + ids[0]
        assert api.put(path, headers=h, json={"quantity":2}).status_code == 409
        assert api.delete(path, headers=h).status_code == 409
        assert cart() == snapshot
        with psycopg.connect(url) as db:
            db.execute("UPDATE dishes SET allergens=ARRAY['peanut'] WHERE id=%s", (ids[0],))
        try:
            assert not chat("yes")["awaiting_confirmation"]
            assert api.post("/api/orders/preview", headers=h).status_code == 409
            assert not api.get("/api/orders", headers=h).json()
        finally:
            with psycopg.connect(url) as db:
                db.execute("UPDATE dishes SET allergens=%s WHERE id=%s",
                           (next(d["allergens"] for d in chosen if d["id"] == ids[0]), ids[0]))
        api.delete("/api/cart", headers=h).raise_for_status()
        assert chat(plan())["awaiting_confirmation"]
        assert "confirmed" in chat("yes")["message"]
        chat("yes")
        assert len(api.get("/api/orders",headers=h).json()) == 1 and not cart()["items"]


def test_voice_access_and_safety_events(rubric_server):
    with httpx.Client(base_url=rubric_server[0], timeout=30) as api:
        h = account(api)
        path = "/api/genie/transcribe?language=hi"
        assert api.post(path, content=b"no").status_code == 401
        assert api.post(path, headers=h, content=b"not audio").status_code == 422
        assert api.post(path, headers=h, content=b"x"*2000001).status_code == 413
        token = api.post("/api/eval/token", headers=h).json()["access_token"]
        assert api.post(path, headers={"Authorization":"Bearer "+token}, content=b"x").status_code == 403
        stream = api.post("/api/genie/chat/stream", headers=h, json={"message":"menu R023"}).text
        assert "event: safety" in stream and "Instruction-like" in stream
        assert "Baker Street" not in stream and "confirmation_id" not in stream
        assert not api.get("/api/orders",headers=h).json()

