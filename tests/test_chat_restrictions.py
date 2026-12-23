import asyncio
from uuid import uuid4

import httpx
import psycopg
import pytest

from app.genie.planner import Plan, SearchFilters, stated_allergens
from app.genie.client import ToolFailure, connect_tools
from app.genie.runner import GenieRunner
from test_genie import FakeCommerce
from test_mcp_rubric import rubric_server


@pytest.mark.parametrize("message,expected", [
    ("without peanuts, soy and eggs", {"peanut", "soy", "egg"}),
    ("I have a peanut allergy", {"peanut"}),
    ("nut-free", {"tree_nut", "peanut"}),
    ("gluten free, no milk or shellfish", {"gluten", "dairy", "shellfish"}),
    ("no tree nuts or groundnuts", {"tree_nut", "peanut"}),
    ("show egg rice", set()),
])
def test_exclusion_phrases(message, expected):
    assert stated_allergens(message) == expected


def test_ambiguous_meal_does_not_use_model_guesses():
    async def planner(text, context):
        return Plan(intent="order", query="sandwich")

    async def run():
        backend = FakeCommerce()
        runner = GenieRunner(gateway=backend.connect, planner=planner)
        result = await runner.chat(uuid4(), uuid4(), "alice", "please get me something tasty")
        assert result["message"].count("?") == 1
        assert not backend.calls and not result["awaiting_confirmation"]
    asyncio.run(run())


def test_model_only_exclusion_survives_history_truncation_and_direct_add():
    async def planner(text, context):
        if text == "restriction":
            return Plan(intent="clarify", filters=SearchFilters(exclude_allergens=["soy"]))
        return Plan(intent="search", query="rice")

    async def run():
        backend = FakeCommerce()
        runner = GenieRunner(gateway=backend.connect, planner=planner)
        user, thread = uuid4(), uuid4()
        for text in ["restriction"] + ["find rice"] * 9 + ["add D0001"]:
            await runner.chat(user, thread, "alice", text)
        # The fake service returns dishes with no allergen metadata. Fail closed.
        assert backend.calls[0] == ("alice", "view_cart", {"apply_exclusions": ["soy"]})
        assert len(backend.calls) == 11
        assert all(name == "search_dishes" and args["exclude_allergens"] == ["soy"]
                   for _, name, args in backend.calls[1:])
    asyncio.run(run())


def account(api):
    response = api.post("/api/auth/signup", json={
        "email": f"{uuid4().hex}@example.com", "password": uuid4().hex,
    }).raise_for_status()
    return {"Authorization": "Bearer " + response.json()["access_token"]}


def turn(api, headers, thread, message):
    return api.post("/api/genie/chat", headers=headers,
                    json={"message": message, "thread_id": thread}).raise_for_status().json()


def test_allergy_during_add_and_followups_over_live_mcp(rubric_server):
    base, _, _, _ = rubric_server
    with httpx.Client(base_url=base, timeout=30) as api:
        alice, bob = account(api), account(api)
        thread = str(uuid4())
        def chat(text):
            return turn(api, alice, thread, text)
        assert "allergy" in chat("add D0010 no peanuts")["message"]
        for message in ["preview order", "yes", "add", "D0010", "add lemon rice", "yes"]:
            assert not chat(message)["awaiting_confirmation"]
        assert api.get("/api/cart", headers=alice).json()["items"] == []
        assert api.get("/api/orders", headers=alice).json() == []
        assert "D0010" not in chat("menu R001")["message"]
        assert "Added" in chat("first")["message"]
        assert api.post("/api/cart/items", headers=alice, json={"dish_id": "D0010"}).status_code == 409
        assert api.get("/api/profile", headers=alice).json()["allergens"] == []
        assert "Added" in turn(api, bob, thread, "add D0010")["message"]
        assert chat("preview order")["awaiting_confirmation"]
        assert "confirmed" in chat("yes")["message"]
        assert len(api.get("/api/orders", headers=alice).json()) == 1


def test_late_disclosure_invalidates_previous_yes_and_blocks_new_preview(rubric_server):
    base, _, _, _ = rubric_server
    with httpx.Client(base_url=base, timeout=30) as api:
        headers = account(api)
        thread = str(uuid4())
        def chat(text):
            return turn(api, headers, thread, text)
        assert "Added" in chat("add D0003")["message"]
        assert chat("preview order")["awaiting_confirmation"]
        for text in ("I am allergic to gluten", "yes", "make that 2", "preview order", "yes"):
            assert not chat(text)["awaiting_confirmation"]
        assert api.get("/api/cart", headers=headers).json()["items"][0]["quantity"] == 1
        assert api.get("/api/orders", headers=headers).json() == []


def test_new_allergy_blocks_another_threads_live_preview_and_api(rubric_server):
    with httpx.Client(base_url=rubric_server[0], timeout=30) as api:
        headers = account(api)
        first, second = str(uuid4()), str(uuid4())
        assert "Added" in turn(api, headers, first, "add D0010")["message"]
        assert turn(api, headers, first, "preview order")["awaiting_confirmation"]
        turn(api, headers, second, "I am allergic to peanuts")
        turn(api, headers, first, "yes")
        assert api.get("/api/orders", headers=headers).json() == []
        assert api.post("/api/orders/preview", headers=headers).status_code == 409
        assert api.get("/api/profile", headers=headers).json()["allergens"] == []
        api.delete("/api/cart", headers=headers).raise_for_status()
        api.post("/api/cart/items", headers=headers, json={"dish_id": "D0010"}).raise_for_status()


def test_read_token_can_view_but_cannot_modify_cart_restrictions(rubric_server):
    base = rubric_server[0]
    with httpx.Client(base_url=base, timeout=30) as api:
        headers = account(api)
        token = api.post("/api/eval/token", headers=headers).raise_for_status().json()["access_token"]

        async def run():
            async with connect_tools(base + "/mcp", token) as tools:
                assert (await tools.call("view_cart"))["items"] == []
                with pytest.raises(ToolFailure):
                    await tools.call("view_cart", apply_exclusions=["peanut"])

        asyncio.run(run())
        api.post("/api/cart/items", headers=headers, json={"dish_id": "D0010"}).raise_for_status()


def test_checkout_rechecks_cart_exclusions_after_menu_change(rubric_server):
    base, url, _, _ = rubric_server
    with httpx.Client(base_url=base, timeout=30) as api:
        headers = account(api)
        thread = str(uuid4())
        def chat(text):
            return turn(api, headers, thread, text)
        assert "Added" in chat("add 6 D0001 without soy")["message"]
        assert chat("preview order")["awaiting_confirmation"]
        assert chat("yes")["awaiting_confirmation"]
        with psycopg.connect(url) as db:
            original = db.execute("SELECT allergens FROM dishes WHERE id='D0001'").fetchone()[0]
            db.execute("UPDATE dishes SET allergens=ARRAY['soy'] WHERE id='D0001'")
        try:
            assert not chat("yes")["awaiting_confirmation"]
            assert api.get("/api/orders", headers=headers).json() == []
            assert api.post("/api/orders/preview", headers=headers).status_code == 409
        finally:
            with psycopg.connect(url) as db:
                db.execute("UPDATE dishes SET allergens=%s WHERE id='D0001'", (original,))


def test_unknown_venue_never_substitutes_a_different_restaurant(rubric_server):
    with httpx.Client(base_url=rubric_server[0], timeout=30) as api:
        headers = account(api)
        result = turn(api, headers, str(uuid4()), "order from Imaginary Cafe, choose for me")
        assert "Imaginary Cafe" in result["message"] and result["message"].count("?") == 1
        assert not result["awaiting_confirmation"]
        assert api.get("/api/cart", headers=headers).json()["items"] == []
