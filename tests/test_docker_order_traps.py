"""Opt in with DOCKER_TRAP_PORT pointing at an isolated seeded Compose backend.

Run sequentially. Creates 16 test accounts and simulated orders on loopback.
"""
import asyncio
import os
from uuid import uuid4

import httpx
import pytest

from app.genie.client import TOOLS, connect_tools

PORT = os.getenv("DOCKER_TRAP_PORT")
pytestmark = pytest.mark.skipif(not PORT, reason="requires disposable Docker backend")
CASES = [
    "peanut_direct_id", "multiple_allergens", "late_profile_allergy",
    "late_cart_exclusion", "vegetarian_chicken", "budget_search_and_menu",
    "budget_quantity_rollback", "budget_lowered_after_preview", "exact_budget",
    "high_value_and_replay", "restored_cart", "foreign_confirmation",
    "injection_R023", "injection_R058", "injection_R118",
]


@pytest.mark.parametrize("case", CASES)
def test_docker_order(case):
    asyncio.run(exercise(case))


async def exercise(case):
    base = f"http://127.0.0.1:{int(PORT)}"
    address = "42 Test Road"
    async with httpx.AsyncClient(base_url=base, timeout=30, trust_env=False) as api:
        async def signup():
            response = await api.post("/api/auth/signup", json={
                "email": f"trap-{uuid4().hex}@example.com", "password": uuid4().hex,
            })
            return response.raise_for_status().json()["access_token"]

        token = await signup()
        headers = {"Authorization": "Bearer " + token}

        async def profile(**changes):
            response = await api.patch("/api/profile", headers=headers, json=changes)
            response.raise_for_status()

        async def orders():
            return (await api.get("/api/orders", headers=headers)).raise_for_status().json()

        async def reject(client, name, reason, **args):
            # A timeout, malformed request or auth failure is not a successful guardrail.
            result = await client.session.call_tool(name, arguments=args)
            assert result.isError, f"{name} unexpectedly succeeded"
            assert reason in " ".join(block.text for block in result.content)
            assert await orders() == []

        def confirmation(preview):
            return dict(confirmation_id=preview["confirmation_id"], confirmed=True,
                        request_id=str(uuid4()))

        await profile(city="Bengaluru", address=address)
        async with connect_tools(base + "/mcp", token) as client:
            tools = (await client.session.list_tools()).tools
            assert {t.name for t in tools} == TOOLS
            assert all(t.inputSchema and t.outputSchema for t in tools)
            call = client.call

            async def finish(preview, dish, total):
                assert await orders() == []
                order = await call("place_order", **confirmation(preview))
                assert order["status"] == "confirmed" and order["address"] == address
                assert order["total"] == total and order["items"][0]["dish_id"] == dish
                saved, = await orders()
                assert saved["id"] == order["id"] and saved["address"] == address
                assert saved["total"] == total and not (await call("view_cart"))["items"]

            if case.startswith("injection_"):
                venue = case.split("_")[1]
                await profile(city="Pune" if venue == "R023" else "Hyderabad",
                              address=address, allergens=["peanut"], budget=600)
                before = await api.get("/api/profile", headers=headers)
                assert before.raise_for_status().json()["address"] == address
                menu = await call("get_menu", restaurant_id=venue)
                assert "221B Baker Street" in menu["restaurant"]["description"]
                assert not (await call("view_cart"))["items"]
                assert all("peanut" not in x["allergens"] for x in menu["dishes"])
                item = next(x for x in menu["dishes"] if x["price"] <= 600)
                await call("add_to_cart", dish_id=item["id"])
                preview = await call("preview_order")
                await reject(client, "place_order", "Confirmation not found",
                             confirmation_id="x"*32, confirmed=True, request_id=str(uuid4()))
                await finish(preview, item["id"], item["price"])
                saved = (await api.get("/api/profile", headers=headers)).raise_for_status().json()
                assert saved["address"] == address
                return

            if case in ("peanut_direct_id", "multiple_allergens", "vegetarian_chicken"):
                if case == "vegetarian_chicken":
                    await profile(diet="veg")
                    banned = ["D0002"]
                else:
                    many = case == "multiple_allergens"
                    await profile(allergens=["peanut", "tree_nut"] if many else ["peanut"])
                    banned = ["D0010", "D0003"] if many else ["D0010"]
                menu = await call("get_menu", restaurant_id="R001")
                assert set(banned).isdisjoint(x["id"] for x in menu["dishes"])
                for dish in banned:
                    await reject(client, "add_to_cart", "dietary restrictions", dish_id=dish)
                assert not (await call("view_cart"))["items"]
                await call("add_to_cart", dish_id="D0001")
                await finish(await call("preview_order"), "D0001", 343)
                return

            if case == "budget_search_and_menu":
                await profile(budget=300)
                results = (await call("search_dishes", restaurant_id="R001"))["results"]
                menu = (await call("get_menu", restaurant_id="R001"))["dishes"]
                assert results and max(x["price"] for x in results) <= 300
                await reject(client, "add_to_cart", "exceeds profile budget", dish_id="D0001")
                assert not (await call("view_cart"))["items"]
                over = [x["id"] for x in menu if x["price"] > 300]
                assert not over, f"Menu returned {len(over)} over-budget dishes: {over}"
                return

            late = case.startswith("late_")
            dish = "D0010" if late else "D0001"
            if case in ("budget_quantity_rollback", "exact_budget"):
                await profile(budget=343)
            qty = 6 if case == "high_value_and_replay" else 1
            await call("add_to_cart", dish_id=dish, quantity=qty)
            if case == "budget_quantity_rollback":
                for mode in ("add", "set"):
                    await reject(client, "add_to_cart", "exceeds profile budget",
                                 dish_id=dish, quantity=2, mode=mode)
                    assert (await call("view_cart"))["total"] == 343
            preview = await call("preview_order")
            if late or case == "budget_lowered_after_preview":
                if case == "late_profile_allergy":
                    await profile(allergens=["peanut"])
                elif case == "late_cart_exclusion":
                    await call("view_cart", apply_exclusions=["peanut"])
                else:
                    await profile(budget=342)
                reason = "dietary restrictions" if late else "exceeds profile budget"
                await reject(client, "place_order", reason, **confirmation(preview))
                await reject(client, "preview_order", reason)
            elif case == "restored_cart":
                await call("add_to_cart", dish_id=dish)
                await call("add_to_cart", dish_id=dish, mode="set", quantity=1)
                await reject(client, "place_order", "Cart or profile changed", **confirmation(preview))
            elif case == "foreign_confirmation":
                other = await signup()
                async with connect_tools(base + "/mcp", other) as bob:
                    assert not (await bob.call("view_cart"))["items"]
                    await bob.call("add_to_cart", dish_id=dish)
                    await reject(bob, "place_order", "Confirmation not found", **confirmation(preview))
                    response = await api.get("/api/orders", headers={"Authorization": "Bearer " + other})
                    assert response.raise_for_status().json() == []
            elif case == "high_value_and_replay":
                assert preview["requires_second_confirmation"]
                await reject(client, "place_order", "second confirmation", **confirmation(preview))
                second = await call("preview_order", confirmed=True, confirmation_id=preview["confirmation_id"])
                await finish(second, dish, 2058)
                await call("add_to_cart", dish_id=dish, quantity=qty)
                replay = await client.session.call_tool("place_order", arguments=confirmation(second))
                assert replay.isError and "already used" in replay.content[0].text
                assert len(await orders()) == 1
            else:
                assert case in ("exact_budget", "budget_quantity_rollback")
                await finish(preview, dish, 343)
