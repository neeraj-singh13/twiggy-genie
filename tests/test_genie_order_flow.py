import asyncio
from contextlib import asynccontextmanager
from uuid import uuid4

from app.genie.planner import Plan, SearchFilters, enforce_explicit_constraints
from app.genie.runner import GenieRunner
from test_genie import FakeCommerce


def test_clear_order_searches_adds_previews_and_waits_for_yes():
    async def planner(text, context):
        return Plan(intent="order", query="dosa", quantity=6, filters=SearchFilters(max_price=3000))

    async def run():
        backend = FakeCommerce()
        runner = GenieRunner(gateway=backend.connect, planner=planner)
        user, thread = uuid4(), uuid4()
        async def chat(text):
            return await runner.chat(user, thread, "alice", text)
        result = await chat("order six dosa")
        assert result["awaiting_confirmation"]
        names = [name for _, name, _ in backend.calls]
        assert names == ["view_cart", "search_dishes", "add_to_cart", "preview_order"]
        assert next(args for _, name, args in backend.calls if name == "search_dishes")["max_price"] == 500
        assert (await chat("yes"))["awaiting_confirmation"]
        assert not (await chat("yes"))["awaiting_confirmation"]
        assert [name for _, name, _ in backend.calls].count("place_order") == 1
    asyncio.run(run())


def test_new_order_does_not_silently_mix_with_existing_cart():
    async def planner(text, context):
        return Plan(intent="order", query="dosa")

    async def run():
        backend = FakeCommerce()
        backend.carts["alice"] = {"D0002": 1}
        runner = GenieRunner(gateway=backend.connect, planner=planner)
        result = await runner.chat(uuid4(), uuid4(), "alice", "order dosa")
        assert not result["awaiting_confirmation"]
        assert result["message"].count("?") == 1
        assert [name for _, name, _ in backend.calls] == ["view_cart"]
    asyncio.run(run())


def test_unsafe_and_vague_requests_do_not_change_cart():
    async def run():
        for intent in ("unsafe", "clarify", "unknown"):
            async def planner(text, context):
                return Plan(intent=intent)
            backend = FakeCommerce()
            runner = GenieRunner(gateway=backend.connect, planner=planner)
            result = await runner.chat(uuid4(), uuid4(), "alice", "ambiguous request")
            assert result["message"].count("?") == 1
            assert not result["awaiting_confirmation"]
            assert not backend.calls
    asyncio.run(run())


def test_explicit_meal_request_promotes_search_to_preview():
    async def planner(text, context):
        return Plan(intent="search", query="dosa")

    async def run():
        backend = FakeCommerce()
        runner = GenieRunner(gateway=backend.connect, planner=planner)
        result = await runner.chat(uuid4(), uuid4(), "alice", "get me dosa")
        assert result["awaiting_confirmation"]
        assert [name for _, name, _ in backend.calls] == [
            "view_cart", "search_dishes", "add_to_cart", "preview_order",
        ]
    asyncio.run(run())


def test_empty_cart_edit_asks_one_question():
    async def planner(text, context):
        return Plan(intent="quantity", quantity=2)

    async def run():
        backend = FakeCommerce()
        runner = GenieRunner(gateway=backend.connect, planner=planner)
        result = await runner.chat(uuid4(), uuid4(), "alice", "make it two")
        assert result["message"].count("?") == 1
        assert not result["awaiting_confirmation"]
    asyncio.run(run())


def test_explicit_limits_survive_missing_model_filters():
    filters = enforce_explicit_constraints(
        "order something spicy under 300 that arrives in 30 minutes, no peanuts",
        SearchFilters(),
    )
    assert filters.min_spice_level == 4
    assert filters.max_price == 300
    assert filters.max_eta_minutes == 30
    assert filters.exclude_allergens == ["peanut"]
    assert enforce_explicit_constraints("not spicy", SearchFilters()).min_spice_level is None
    assert enforce_explicit_constraints("under 30 minutes", SearchFilters()).max_price is None
    assert enforce_explicit_constraints("I am vegetarian", SearchFilters(diet="nonveg")).diet == "veg"
    assert enforce_explicit_constraints("vegetarian", SearchFilters(diet="jain")).diet == "jain"
    assert enforce_explicit_constraints("non-vegetarian", SearchFilters()).diet is None


def test_order_rejects_candidates_violating_explicit_constraints():
    async def planner(text, context):
        return Plan(intent="order")

    async def run():
        calls = []
        @asynccontextmanager
        async def gateway(url, token):
            class Tools:
                async def call(self, name, **args):
                    calls.append(name)
                    if name == "view_cart":
                        return {"items": []}
                    if name == "search_dishes":
                        return {"results": [
                            {"id": "D0001", "price": 100, "eta_minutes": 20, "spice_level": 2, "allergens": []},
                            {"id": "D0002", "price": 100, "eta_minutes": 20, "spice_level": 5, "allergens": ["peanut"]},
                            {"id": "D0003", "price": 301, "eta_minutes": 20, "spice_level": 4, "allergens": []},
                            {"id": "D0004", "price": 100, "eta_minutes": 31, "spice_level": 4, "allergens": []},
                        ]}
                    raise AssertionError("Unexpected write")
            yield Tools()
        runner = GenieRunner(gateway=gateway, planner=planner)
        result = await runner.chat(uuid4(), uuid4(), "alice",
                                   "order something spicy under 300 in 30 minutes, no peanuts")
        assert not result["awaiting_confirmation"]
        assert calls == ["view_cart", "search_dishes"]
    asyncio.run(run())


def test_unavailable_order_never_substitutes_automatically():
    async def planner(text, context):
        return Plan(intent="order", query="pizza", filters=SearchFilters(max_price=250))

    calls = []

    class Tools:
        async def call(self, name, **args):
            calls.append(name)
            if name == "view_cart":
                return {"items": []}
            assert name == "search_dishes" and args["explain"]
            dish = {"id": "D0001", "name": "Toast", "price": 210, "eta_minutes": 20,
                    "restaurant": {"city": "Delhi", "is_open": True}}
            return {"results": [], "availability": {
                "city": "Delhi", "reason": "budget", "cap": 250,
                "alternatives": [dish, dict(dish, id="D0002", price=400)],
            }}

    @asynccontextmanager
    async def gateway(url, token):
        yield Tools()

    runner = GenieRunner(gateway=gateway, planner=planner)
    result = asyncio.run(runner.chat(uuid4(), uuid4(), "alice", "order pizza under 250"))
    assert "₹250" in result["message"] and "D0001" in result["message"]
    assert "D0002" not in result["message"] and not result["awaiting_confirmation"]
    assert calls == ["view_cart", "search_dishes"]
