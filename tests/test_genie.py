import asyncio
from contextlib import asynccontextmanager
from uuid import uuid4

from app.genie.client import ToolFailure
from app.genie.graph import is_yes
from app.genie.runner import GenieRunner


class FakeCommerce:
    def __init__(self):
        self.calls = []
        self.carts = {}
        self.previews = {}

    @asynccontextmanager
    async def connect(self, url, token):
        parent = self

        class Tools:
            async def call(self, name, **args):
                parent.calls.append((token, name, args))
                cart = parent.carts.setdefault(token, {})
                if name == "search_dishes":
                    return {"results": [
                        {"id": "D0001", "name": "Dosa", "price": 343, "eta_minutes": 20},
                        {"id": "D0002", "name": "Another dosa", "price": 286, "eta_minutes": 22},
                    ]}
                if name == "add_to_cart":
                    dish = args["dish_id"]
                    cart[dish] = args["quantity"] if args.get("mode") == "set" else cart.get(dish, 0) + args["quantity"]
                if name == "remove_from_cart":
                    cart.pop(args["dish_id"], None)
                items = [{"dish_id": key, "name": "Dish " + key, "quantity": qty, "unit_price": 343}
                         for key, qty in cart.items()]
                snapshot = {"items": items, "total": sum(i["quantity"] * 343 for i in items),
                            "eta_minutes": 20, "restaurant_id": "R001"}
                if name in ("view_cart", "add_to_cart", "remove_from_cart"):
                    return snapshot
                if name == "preview_order":
                    if args:
                        return {"confirmation_id": "second-id", "requires_second_confirmation": False}
                    return {"confirmation_id": "first-id", "cart": snapshot,
                            "requires_second_confirmation": snapshot["total"] > 2000}
                if name == "place_order":
                    cart.clear()
                    return {"id": "order-123", "total": snapshot["total"]}
                raise ToolFailure("Unexpected tool")

        yield Tools()


def test_local_search_separates_food_from_location():
    from app.genie.planner import rule_plan

    for message, food, city in [
        ("Find dosa in my city", "dosa", None),
        ("Find masala dosa near me", "masala dosa", None),
        ("Show paneer in Delhi", "paneer", "Delhi"),
    ]:
        plan = rule_plan(message, {})
        assert plan.query == food
        assert plan.filters.city == city


def test_confirmation_requires_later_standalone_yes():
    async def run():
        backend = FakeCommerce()
        runner = GenieRunner(gateway=backend.connect)
        user, thread = uuid4(), uuid4()
        async def chat(message):
            return await runner.chat(user, thread, "alice", message)
        assert not (await chat("yes"))["awaiting_confirmation"]
        await chat("add D0001")
        result = await chat("place my order")
        assert result["awaiting_confirmation"] and "Preview" in result["message"]
        assert all(name != "place_order" for _, name, _ in backend.calls)
        await chat("yes but add D0002")
        assert all(name != "place_order" for _, name, _ in backend.calls)
        assert not (await chat("yes"))["awaiting_confirmation"]
        await chat("preview order")
        assert not (await chat("yes please"))["awaiting_confirmation"]
        assert [name for _, name, _ in backend.calls].count("place_order") == 1
        await chat("yes")
        assert [name for _, name, _ in backend.calls].count("place_order") == 1
    asyncio.run(run())
    assert not any(is_yes(x) for x in ["yes, order it", "yesterday", "no", "say yes"])


def test_multi_turn_choices_edits_and_high_value_confirmation():
    async def run():
        backend = FakeCommerce()
        runner = GenieRunner(gateway=backend.connect)
        user, thread = uuid4(), uuid4()
        async def chat(message):
            return await runner.chat(user, thread, "alice", message)
        ambiguous = await chat("add 2 dosa")
        assert ambiguous["message"].count("?") == 1
        await chat("second")
        assert backend.carts["alice"] == {"D0002": 2}
        await chat("make that 6")
        assert backend.carts["alice"] == {"D0002": 6}
        assert (await chat("order"))["awaiting_confirmation"]
        first = await chat("yes")
        assert first["awaiting_confirmation"] and "Say yes again" in first["message"]
        assert not any(name == "place_order" for _, name, _ in backend.calls)
        assert not (await chat("yes"))["awaiting_confirmation"]
        assert backend.calls[-1][1] == "place_order"
        assert backend.calls[-1][2]["confirmation_id"] == "second-id"
    asyncio.run(run())


def test_threads_and_users_cannot_share_confirmation():
    async def run():
        backend = FakeCommerce()
        runner = GenieRunner(gateway=backend.connect)
        alice, bob, thread = uuid4(), uuid4(), uuid4()
        await runner.chat(alice, thread, "alice", "add D0001")
        await runner.chat(alice, thread, "alice", "preview order")
        await runner.chat(bob, thread, "bob", "yes")
        await runner.chat(alice, uuid4(), "alice", "yes")
        assert not any(name == "place_order" for _, name, _ in backend.calls)
        await asyncio.gather(
            runner.chat(alice, thread, "alice", "yes"),
            runner.chat(alice, thread, "alice", "yes"),
        )
        assert [name for _, name, _ in backend.calls].count("place_order") == 1
    asyncio.run(run())


def test_failed_preview_never_enables_order():
    async def run():
        backend = FakeCommerce()
        original = backend.connect
        @asynccontextmanager
        async def failing(url, token):
            async with original(url, token) as tools:
                class Wrapper:
                    async def call(self, name, **args):
                        if name == "preview_order":
                            raise ToolFailure("Preview rejected")
                        return await tools.call(name, **args)
                yield Wrapper()
        runner = GenieRunner(gateway=failing)
        user, thread = uuid4(), uuid4()
        await runner.chat(user, thread, "alice", "add D0001")
        assert not (await runner.chat(user, thread, "alice", "order"))["awaiting_confirmation"]
        await runner.chat(user, thread, "alice", "yes")
        assert not any(name == "place_order" for _, name, _ in backend.calls)
    asyncio.run(run())


def test_new_food_category_replaces_stale_search_even_if_model_refines():
    from app.genie.planner import Plan, SearchFilters

    async def stale_plan(text, context):
        if not context["previous_search"]:
            return Plan(intent="search", query="dosa", filters=SearchFilters(exclude_allergens=["peanut"]))
        return Plan(intent="refine", query="dosa", filters=SearchFilters(diet="nonveg"))

    async def run():
        for planner in (None, stale_plan):
            backend = FakeCommerce()
            runner = GenieRunner(gateway=backend.connect, planner=planner)
            user, thread = uuid4(), uuid4()
            await runner.chat(user, thread, "alice", "Find dosa in my city")
            for text in ("give non veg dish", "show me non-vegetarian options under 300", "suggest nonveg food"):
                count = len(backend.calls)
                await runner.chat(user, thread, "alice", text)
                searches = [args for _, name, args in backend.calls[count:] if name == "search_dishes"]
                assert len(searches) == 1
                assert "q" not in searches[0] and searches[0]["veg_type"] == "nonveg"
                if "300" in text:
                    assert searches[0]["max_price"] == 300
                if planner:
                    assert searches[0]["exclude_allergens"] == ["peanut"]
    asyncio.run(run())


def test_search_refinement_and_clarification_followups():
    async def run():
        backend = FakeCommerce()
        runner = GenieRunner(gateway=backend.connect)
        user, thread = uuid4(), uuid4()
        async def chat(message):
            return await runner.chat(user, thread, "alice", message)
        await chat("find dosa under 400")
        await chat("make it under 300")
        search_calls = [args for _, name, args in backend.calls if name == "search_dishes"]
        assert search_calls[-1]["q"] == "dosa" and search_calls[-1]["max_price"] == 300
        await chat("add")
        await chat("D0001")
        question = await chat("change quantity")
        assert question["message"].count("?") == 1
        await chat("3")
        assert backend.carts["alice"]["D0001"] == 3
        await chat("remove 1 D0001")
        assert backend.carts["alice"]["D0001"] == 2
    asyncio.run(run())
