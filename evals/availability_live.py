"""Run inside the live Gemini backend container from /app. Creates one test user per case."""
import json
import os
import re
from pathlib import Path
from uuid import uuid4

import httpx

CASES = [
    ("missing", "Delhi", "dosa", {}, "No menu"),
    ("closed", "Chennai", "Butter Chicken", {}, "closed"),
    ("diet", "Delhi", "Butter Chicken", {"diet": "veg"}, "diet"),
    ("allergen", "Delhi", "Bhel Puri", {"allergens": ["peanut"]}, "peanut"),
    ("budget", "Delhi", "Prawn Curry", {"budget": 300}, "₹300"),
]


def load(name):
    return {row["id"]: row for row in json.loads(Path(name).read_text(encoding="utf-8"))}


def main():
    assert os.environ["GENIE_PROVIDER"] == "gemini" and os.environ["GENIE_USE_LLM"] == "1"
    print("Gemini", os.getenv("GENIE_MODEL"))
    dishes, venues = load("dishes.json"), load("restaurants.json")
    failed = []
    for reason, city, query, profile, expected in CASES:
        try:
            with httpx.Client(base_url="http://127.0.0.1:8000/api/", timeout=100, trust_env=False) as client:
                token = client.post("auth/signup", json={
                    "city": city, "email": f"availability-{uuid4().hex}@example.com", "password": uuid4().hex,
                }).raise_for_status().json()["access_token"]
                client.headers["Authorization"] = "Bearer " + token
                if profile:
                    client.patch("profile", json=profile).raise_for_status()
                reply = client.post("genie/chat", json={
                    "message": f"Find {query} in my city", "thread_id": str(uuid4()),
                }).raise_for_status().json()
                text = reply["message"]
                print(reason, text)
                assert city in text and expected in text and query.casefold() in text.casefold()
                if reason == "budget":
                    assert "₹395" in text
                ids = re.findall(r"\bD\d{4}\b", text)
                assert 1 <= len(ids) <= 3 and len(set(ids)) == len(ids)
                for key in ids:
                    d = dishes[key]
                    venue = venues[d["restaurant_id"]]
                    assert venue["is_open"] and venue["city"] == city
                    assert query.casefold() not in d["name"].casefold()
                    assert d["name"] in text and f"₹{d['price']}" in text
                    assert not set(profile.get("allergens", [])).intersection(d["allergens"])
                    assert d["price"] <= profile.get("budget", 10000)
                    if profile.get("diet") == "veg":
                        assert d["veg_type"] == "veg"
                assert not reply["awaiting_confirmation"]
                assert not client.get("cart").raise_for_status().json()["items"]
                print("PASS", reason)
        except (AssertionError, httpx.HTTPError, KeyError) as exc:
            failed.append(reason)
            print("FAIL", reason, str(exc))
    assert not failed, failed


if __name__ == "__main__":
    main()
