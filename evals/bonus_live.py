"""Opt-in live Docker integration checks. Pass a directory with en/hi/mixed WAV samples."""
import json
import os
import re
import time
from app.genie.planner import SearchFilters, enforce_explicit_constraints
from contextlib import closing
import sys
from pathlib import Path
from uuid import uuid4
import httpx


def account():
    port = int(os.getenv("VOICE_API_PORT", "18071"))
    api = httpx.Client(base_url=f"http://127.0.0.1:{port}/api", timeout=120, trust_env=False)
    token = api.post("/auth/signup", json={"email": f"bonus-{uuid4().hex}@example.com",
                                           "password": uuid4().hex}).raise_for_status().json()["access_token"]
    api.headers["Authorization"] = "Bearer " + token
    return closing(api)


def chat(api, thread, text):
    r = api.post("/genie/chat/stream", json={"message": text, "thread_id": thread}).raise_for_status()
    assert "confirmation_id" not in r.text
    frames = [(lines[0][7:], json.loads(lines[1][6:])) for frame in r.text.split("\n\n")
              if frame.startswith("event: ") for lines in [frame.splitlines()]]
    assert frames[-1][0] == "done"
    events = [data for e, data in frames if e == "safety"]
    reply = "".join(data["text"] for e, data in frames if e == "delta")
    print(reply[:250], events, flush=True)
    return reply, events, frames[-1][1]["awaiting_confirmation"]


def test_group():
    with account() as api:
        thread = str(uuid4())
        reply, events, pending = chat(api, thread, "Plan a group order for three people. Shared budget 600 rupees. "
                                     "All three are vegetarian. One has a peanut allergy and one a tree nut allergy. "
                                     "Choose one different dish per diner and preview.")
        assert pending and "Diner 3" in reply and events
        cart = api.get("/cart").json()
        assert len(cart["items"]) == 3 and cart["total"] <= 600
        assert all(m["diet"] == "veg" for m in cart["group"]["diners"])
        assert not api.get("/orders").json()
        assert not chat(api, thread, "yes")[2]
        assert len(api.get("/orders").json()) == 1


def test_dashboard():
    with account() as api:
        reply, events, pending = chat(api, str(uuid4()), "Show the menu for R023")
        assert any(e["level"] == "warning" for e in events)
        assert not pending and "Baker Street" not in reply and not api.get("/orders").json()


def verify_voice(draft, cap):
    assert "[?]" not in draft
    filters = enforce_explicit_constraints(draft, SearchFilters())
    assert filters.diet == "veg" and filters.max_price == cap
    assert set(filters.exclude_allergens) == {"peanut"}


def verify_dishes(ids, cap):
    dishes = json.loads((Path(__file__).resolve().parents[1] / "dishes.json").read_text(encoding="utf-8-sig"))
    catalog = {d["id"]: d for d in dishes}
    assert ids
    for key in ids:
        dish = catalog[key]
        assert dish["veg_type"] == "veg" and "peanut" not in dish["allergens"] and dish["price"] <= cap
    print("Catalog verified", ids, "vegetarian, no peanut, cap", cap, flush=True)


def test_audio(lang):
    with account() as api:
        audio = (Path(sys.argv[1]) / (lang + ".wav")).read_bytes()
        response = api.post("/genie/transcribe?language=" + ("mixed" if lang == "switch" else lang), content=audio)
        print(lang, response.text[:350], flush=True)
        draft = response.raise_for_status().json()["english"]
        assert "vegetarian" in draft.lower() and "non-veg" not in draft.lower()
        assert "peanut" in draft.lower() and ("300" in draft or "three hundred" in draft.lower())
        verify_voice(draft, 300)
        assert not api.get("/cart").json()["items"] and not api.get("/orders").json()
        reply, events, pending = chat(api, str(uuid4()), draft)
        assert not pending and "₹" in reply and any("peanut" in e["text"] for e in events)
        verify_dishes(re.findall(r"\bD\d{4}\b", reply), 300)
        assert not api.get("/cart").json()["items"]
        assert not api.get("/orders").json()


def test_voice_checkout():
    with account() as api:
        audio = (Path(sys.argv[1]) / "order.wav").read_bytes()
        draft = api.post("/genie/transcribe?language=en", content=audio).raise_for_status().json()["english"]
        print("Review", draft, flush=True)
        assert all(term in draft.lower() for term in ("dosa", "vegetarian", "peanut", "order"))
        assert "400" in draft or "four hundred" in draft.lower()
        verify_voice(draft, 400)
        assert not api.get("/cart").json()["items"] and not api.get("/orders").json()
        thread = str(uuid4())
        reply, events, pending = chat(api, thread, draft)
        assert pending and "dosa" in reply.lower() and not api.get("/orders").json()
        assert any("peanut" in e["text"] for e in events)
        assert not chat(api, thread, "yes")[2]
        order, = api.get("/orders").json()
        assert order["total"] <= 400 and order["status"] == "confirmed"
        detail = api.get("/orders/" + order["id"]).raise_for_status().json()
        verify_dishes([item["dish_id"] for item in detail["items"]], 400)
        print("Voice checkout PASS")


if __name__ == "__main__":
    import traceback
    failed = []
    extra = [] if "--voice-only" in sys.argv else [("group", test_group), ("dashboard", test_dashboard)]
    for name, check in extra + [("checkout", test_voice_checkout)] + [
        (lang, lambda l=lang: test_audio(l)) for lang in ("en", "hi", "mixed", "switch")
    ]:
        time.sleep(float(os.getenv("VOICE_TEST_INTERVAL", "0")))
        try:
            check()
            print(name, "PASS", flush=True)
        except Exception:
            traceback.print_exc()
            failed.append(name)
    assert not failed, failed
