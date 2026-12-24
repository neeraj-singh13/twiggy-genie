from uuid import uuid4

import psycopg
import pytest

from app.commerce import distance_km, eta
from seed import apply_seed, load_dataset


@pytest.fixture
def commerce(database):
    client, url = database
    with psycopg.connect(url) as conn:
        apply_seed(conn, *load_dataset())
    return client, url


def signup(client, email):
    response = client.post("/api/auth/signup", json={"email": email, "password": "test-password-123"})
    assert response.status_code == 201
    return {"Authorization": "Bearer " + response.json()["access_token"]}


def add(client, headers, dish="D0001", quantity=1):
    return client.post("/api/cart/items", headers=headers, json={"dish_id": dish, "quantity": quantity})


def checkout(client, headers, request_id=None):
    preview = client.post("/api/orders/preview", headers=headers)
    if preview.status_code != 200:
        return preview
    data = preview.json()
    token = data["confirmation_id"]
    if data["requires_second_confirmation"]:
        response = client.post("/api/orders/confirm", headers=headers, json={"confirmed": True, "confirmation_id": token})
        assert response.status_code == 200
        token = response.json()["confirmation_id"]
    return client.post("/api/orders", headers=headers, json={
        "confirmed": True, "request_id": str(request_id or uuid4()), "confirmation_id": token,
    })


def test_distance_and_eta():
    assert distance_km(12, 77, 12, 77) == 0
    assert 110 < distance_km(0, 0, 1, 0) < 112
    assert eta(10, 25) == 70
    assert eta(10, 0.1) == 11


def test_menu_budget_boundary_and_reset(commerce):
    client, _ = commerce
    headers = signup(client, "menu-budget@example.com")
    def menu():
        return client.get("/api/restaurants/R001/menu", headers=headers,
                          params={"exclude_allergens": "peanut"}).raise_for_status().json()["dishes"]

    baseline = menu()
    assert all("peanut" not in d["allergens"] for d in baseline)
    assert min(d["price"] for d in baseline) < 286 < max(d["price"] for d in baseline)
    assert any(d["price"] == 286 for d in baseline)
    for cap in (286, 1, None):
        client.patch("/api/profile", headers=headers, json={"budget": cap}).raise_for_status()
        assert menu() == [d for d in baseline if cap is None or d["price"] <= cap]


def test_dish_search_ignores_restaurant_names_before_ranking(commerce):
    client, _ = commerce
    headers = signup(client, "dish-search@example.com")

    def search(q, limit=5, city="Delhi"):
        return client.get("/api/search", headers=headers, params={
            "city": city, "q": q, "limit": limit,
        }).raise_for_status().json()

    assert search("dosa") == {"total": 0, "results": []}
    for q, city in [("DoSa", "Bengaluru"), ("paneer", "Delhi"), ("chicken", "Delhi")]:
        matches = search(q, 300, city)
        assert matches["total"] == len(matches["results"]) > 0
        assert all(q.casefold() in d["name"].casefold() for d in matches["results"])
        assert search(q, city=city)["results"] == matches["results"][:5]
    assert search("Dosa Junction")["total"] == 0
    assert [d["id"] for d in search("d1259")["results"]] == ["D1259"]


def test_search_filters_and_menu(commerce):
    client, _ = commerce
    headers = signup(client, "search@example.com")
    spicy = client.get("/api/search", headers=headers, params={"min_spice_level": 4})
    assert spicy.status_code == 200
    assert all(d["spice_level"] >= 4 for d in spicy.json()["results"])
    assert client.get("/api/search", headers=headers, params={"min_spice_level": 6}).status_code == 422
    assert client.patch("/api/profile", headers=headers, json={"lat": 13.04221, "lng": 77.61355}).status_code == 200
    params = {
        "city": "Bengaluru", "restaurant_id": "R001", "cuisine": "South Indian",
        "q": "Mysore", "diet": "veg", "jain_friendly": "false", "spice_level": 4,
        "min_price": 300, "max_price": 350, "min_rating": 4, "min_restaurant_rating": 4,
        "max_prep_minutes": 10, "max_eta_minutes": 10, "max_distance_km": 0,
        "exclude_allergens": "peanut", "is_open": "true",
    }
    response = client.get("/api/search", headers=headers, params=params)
    assert response.status_code == 200
    assert [d["id"] for d in response.json()["results"]] == ["D0001"]
    assert response.json()["results"][0]["eta_minutes"] == 10
    assert client.get("/api/search", headers=headers, params={**params, "max_price": 320}).json()["total"] == 0
    assert client.get("/api/search", headers=headers, params={"min_price": 20, "max_price": 10}).status_code == 422
    assert client.get("/api/search", headers=headers, params={"spice_level": 6}).status_code == 422
    for filter_value in (
        {"q": "no-such-dish"}, {"cuisine": "Chinese"}, {"diet": "jain"}, {"veg_type": "nonveg"},
        {"jain_friendly": "true"}, {"spice_level": 1}, {"min_price": 344},
        {"max_price": 342}, {"min_rating": 4.2}, {"min_restaurant_rating": 4.8},
        {"max_prep_minutes": 9}, {"max_eta_minutes": 9}, {"is_open": "false"},
    ):
        result = client.get("/api/search", headers=headers, params={"restaurant_id": "R001", **filter_value})
        assert result.status_code == 200
        assert "D0001" not in {d["id"] for d in result.json()["results"]}, filter_value
    assert client.get("/api/search", headers=headers, params={"exclude_allergens": "unknown"}).status_code == 422
    excluded = client.get("/api/search", headers=headers, params={"restaurant_id": "R001", "exclude_allergens": "gluten"})
    assert "D0003" not in {d["id"] for d in excluded.json()["results"]}
    assert client.get("/api/search", headers=headers, params={"city": "Mumbai", "restaurant_id": "R001"}).json()["total"] == 0
    client.patch("/api/profile", headers=headers, json={"lat": 13.05221, "lng": 77.61355, "budget": 300})
    assert client.get("/api/search", headers=headers, params={"restaurant_id": "R001", "max_distance_km": 0}).json()["total"] == 0
    affordable = client.get("/api/search", headers=headers, params={"restaurant_id": "R001"}).json()["results"]
    assert affordable and all(d["price"] <= 300 for d in affordable)
    limited = client.get("/api/restaurants/R001/menu", headers=headers).raise_for_status().json()["dishes"]
    assert len(limited) == 15
    assert {d["id"] for d in limited} == {d["id"] for d in affordable}
    client.patch("/api/profile", headers=headers, json={"budget": None}).raise_for_status()
    menu = client.get("/api/restaurants/R001/menu", headers=headers)
    assert menu.status_code == 200 and len(menu.json()["dishes"]) == 25
    assert client.get("/api/restaurants/missing/menu", headers=headers).status_code == 404


def test_diet_allergens_and_budget_enforced(commerce):
    client, _ = commerce
    headers = signup(client, "diet@example.com")
    client.patch("/api/profile", headers=headers, json={"diet": "jain", "allergens": ["gluten"], "budget": 300})
    results = client.get("/api/search", headers=headers, params={"restaurant_id": "R001"}).json()["results"]
    assert results and all(d["veg_type"] == "veg" and d["jain_friendly"] and "gluten" not in d["allergens"] for d in results)
    assert add(client, headers, "D0001").status_code == 409
    assert add(client, headers, "D0003").status_code == 409
    assert client.get("/api/cart", headers=headers).json()["items"] == []
    client.patch("/api/profile", headers=headers, json={"diet": "eggetarian", "allergens": [], "budget": None})
    assert add(client, headers, "D0002").status_code == 409
    menu = client.get("/api/restaurants/R007/menu", headers=headers).json()["dishes"]
    assert all(d["veg_type"] in ("veg", "egg") for d in menu)
    egg = next(d for d in menu if d["veg_type"] == "egg")
    assert add(client, headers, egg["id"]).status_code == 200
    client.patch("/api/profile", headers=headers, json={"budget": 1})
    assert checkout(client, headers).status_code == 409


def test_cart_rules_and_closed_restaurants(commerce):
    client, url = commerce
    alice = signup(client, "cart-a@example.com")
    bob = signup(client, "cart-b@example.com")
    assert add(client, alice, quantity=2).status_code == 200
    assert add(client, alice, "D0026").status_code == 409
    assert add(client, alice, quantity=19).status_code == 422
    assert client.get("/api/cart", headers=bob).json()["items"] == []
    assert client.put("/api/cart/items/D0001", headers=bob, json={"quantity": 1}).status_code == 404
    assert client.delete("/api/cart/items/D0001", headers=bob).status_code == 404
    assert client.put("/api/cart/items/D0001", headers=alice, json={"quantity": 1}).status_code == 200
    with psycopg.connect(url) as conn:
        conn.execute("UPDATE restaurants SET is_open=false WHERE id='R001'")
    assert checkout(client, alice).status_code == 409
    assert add(client, bob).status_code == 409
    assert client.get("/api/search", headers=alice, params={"restaurant_id": "R001"}).json()["total"] == 0
    closed = client.get("/api/search", headers=alice, params={"restaurant_id": "R001", "is_open": "false"}).json()
    assert closed["total"] == 25
    assert client.delete("/api/cart/items/D0001", headers=alice).json()["items"] == []
    assert client.delete("/api/cart", headers=alice).status_code == 200


def test_order_lifecycle_confirmation_idempotency_and_isolation(commerce):
    client, _ = commerce
    alice = signup(client, "order-a@example.com")
    bob = signup(client, "order-b@example.com")
    assert checkout(client, alice).status_code == 409
    assert add(client, alice, quantity=2).status_code == 200
    preview = client.post("/api/orders/preview", headers=alice).json()
    token = preview["confirmation_id"]
    for invalid in (False, 1, "true"):
        assert client.post("/api/orders", headers=alice, json={
            "confirmed": invalid, "request_id": str(uuid4()), "confirmation_id": token,
        }).status_code == 422
    request_id = uuid4()
    body = {"confirmed": True, "request_id": str(request_id), "confirmation_id": token}
    response = client.post("/api/orders", headers=alice, json=body)
    assert response.status_code == 201
    order = response.json()
    assert order["status"] == "confirmed" and order["total"] == 686
    assert order["items"][0]["quantity"] == 2
    assert client.post("/api/orders", headers=alice, json=body).status_code == 409
    assert client.get("/api/cart", headers=alice).json()["items"] == []
    path = "/api/orders/" + order["id"]
    assert client.get("/api/orders", headers=bob).json() == []
    assert client.get(path, headers=bob).status_code == 404
    assert client.post(path + "/advance", headers=bob).status_code == 404
    assert client.post(path + "/cancel", headers=bob).status_code == 404
    for status in ("preparing", "out_for_delivery", "delivered"):
        assert client.post(path + "/advance", headers=alice).json()["status"] == status
    assert client.post(path + "/advance", headers=alice).status_code == 409
    assert client.post(path + "/cancel", headers=alice).status_code == 409
    assert [e["status"] for e in client.get(path, headers=alice).json()["events"]] == [
        "confirmed", "preparing", "out_for_delivery", "delivered",
    ]
    assert add(client, alice).status_code == 200
    second = checkout(client, alice).json()
    cancel_path = "/api/orders/" + second["id"]
    assert client.post(cancel_path + "/cancel", headers=alice).json()["status"] == "cancelled"
    assert client.post(cancel_path + "/advance", headers=alice).status_code == 409


def test_availability_reasons_and_filtered_alternatives(commerce):
    client, _ = commerce
    headers = signup(client, "availability@example.com")
    for city, query, filters, reason in [
        ("Delhi", "dosa", {}, "missing"),
        ("Chennai", "Butter Chicken", {}, "closed"),
        ("Delhi", "Butter Chicken", {"diet": "veg"}, "diet"),
        ("Delhi", "Bhel Puri", {"exclude_allergens": "peanut"}, "allergen"),
        ("Delhi", "Prawn Curry", {"max_price": 300}, "budget"),
        ("Delhi", "Butter Chicken", {"max_eta_minutes": 0}, "filters"),
    ]:
        result = client.get("/api/search", headers=headers, params={
            "city": city, "q": query, "explain": True, **filters,
        }).raise_for_status().json()
        assert result["results"] == [] and result["total"] == 0
        info = result["availability"]
        assert info["city"] == city and info["reason"] == reason
        if reason == "allergen":
            assert info["conflicts"] == ["peanut"]
        if reason == "budget":
            assert info["lowest_price"] == 395
        options = info["alternatives"]
        if reason == "filters":
            assert options == []
            continue
        assert 1 <= len(options) <= 3
        for dish in options:
            assert dish["restaurant"]["city"] == city and dish["restaurant"]["is_open"]
            assert query.casefold() not in dish["name"].casefold()
            assert dish["price"] <= filters.get("max_price", 10000)
            assert filters.get("exclude_allergens") not in dish["allergens"]
            if reason in ("missing", "diet"):
                assert dish["veg_type"] == "veg"

    client.patch("/api/profile", headers=headers, json={
        "city": "Delhi", "budget": 1, "allergens": ["peanut"],
    }).raise_for_status()
    for query, reason in [("Bhel Puri", "allergen"), ("Prawn Curry", "budget")]:
        info = client.get("/api/search", headers=headers, params={
            "q": query, "explain": True,
        }).raise_for_status().json()["availability"]
        assert info["reason"] == reason and info["cap"] == 1
        assert not info["alternatives"]
