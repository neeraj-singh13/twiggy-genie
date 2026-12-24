import hashlib
import json
import math
import statistics
from datetime import datetime, timedelta, timezone
from typing import Annotated, Literal
from uuid import UUID, uuid4

from fastapi import APIRouter, HTTPException, Query
from pydantic import Field, field_validator

from app.core import ALLERGENS, AccessUser, CITY_CENTRES, City, DB, Diet, StrictModel, User
from app.security import hash_token, new_token
from app.group import Group, cheapest
from psycopg.types.json import Jsonb

router = APIRouter(prefix="/api")
SPEED_KMH = 25
CONFIRMATION_SECONDS = 300
SECOND_CONFIRMATION_THRESHOLD = 2000
JOINED = """SELECT d.*, r.name AS restaurant_name, r.city, r.cuisine, r.lat, r.lng,
    r.rating AS restaurant_rating, r.is_open, r.open_hours, r.price_band
    FROM dishes d JOIN restaurants r ON r.id=d.restaurant_id"""


def distance_km(lat1, lng1, lat2, lng2):
    a, b = math.radians(lat1), math.radians(lat2)
    delta_lat, delta_lng = b - a, math.radians(lng2 - lng1)
    h = math.sin(delta_lat / 2) ** 2 + math.cos(a) * math.cos(b) * math.sin(delta_lng / 2) ** 2
    return 6371 * 2 * math.asin(math.sqrt(min(1, max(0, h))))


def eta(prep, distance):
    return prep + math.ceil(distance / SPEED_KMH * 60)


def allowed(dish, diet, allergens):
    if set(dish["allergens"]) & set(allergens):
        return False
    if diet == "veg":
        return dish["veg_type"] == "veg"
    if diet == "jain":
        return dish["veg_type"] == "veg" and dish["jain_friendly"]
    if diet == "eggetarian":
        return dish["veg_type"] in ("veg", "egg")
    return True


def profile_for(db, user_id, lock=False):
    query = "SELECT * FROM profiles WHERE user_id=%s" + (" FOR SHARE" if lock else "")
    row = db.execute(query, (user_id,)).fetchone()
    if not row:
        raise HTTPException(404, "Profile not found")
    # Apply temporary cart restrictions to commerce only. Never edit the saved profile.
    cart = db.execute("SELECT excluded_allergens FROM carts WHERE user_id=%s", (user_id,)).fetchone()
    if cart:
        row["allergens"] = sorted(set(row["allergens"]) | set(cart["excluded_allergens"]))
    return row


def location(profile, city):
    return (profile["lat"], profile["lng"]) if city == profile["city"] else CITY_CENTRES[city]


def dish_result(row, lat, lng):
    distance = distance_km(lat, lng, row["lat"], row["lng"])
    return {
        **{key: row[key] for key in (
            "id", "restaurant_id", "name", "veg_type", "jain_friendly", "spice_level",
            "allergens", "price", "prep_minutes", "rating",
        )},
        "restaurant": {key: row[key] for key in (
            "restaurant_name", "city", "cuisine", "restaurant_rating", "is_open",
            "open_hours", "price_band", "lat", "lng",
        )},
        "distance_km": round(distance, 3),
        "eta_minutes": eta(row["prep_minutes"], distance),
    }


@router.get("/restaurants")
def search_restaurants(
    db: DB, user: User, city: City | None = None, cuisine: str | None = None,
    q: str | None = None, is_open: bool | None = True,
    min_rating: Annotated[float | None, Query(ge=0, le=5)] = None,
    limit: Annotated[int, Query(ge=1, le=120)] = 30,
):
    profile = profile_for(db, user["user_id"])
    city = city or profile["city"]
    lat, lng = location(profile, city)
    rows = db.execute(JOINED + " WHERE r.city=%s", (city,)).fetchall()
    results = {}
    for row in rows:
        if is_open is not None and row["is_open"] != is_open:
            continue
        if cuisine and row["cuisine"].casefold() != cuisine.casefold():
            continue
        if q and q.casefold() not in row["restaurant_name"].casefold():
            continue
        if min_rating is not None and row["restaurant_rating"] < min_rating:
            continue
        if not allowed(row, profile["diet"], profile["allergens"]):
            continue
        if profile["budget"] is not None and row["price"] > profile["budget"]:
            continue
        distance = distance_km(lat, lng, row["lat"], row["lng"])
        minutes = eta(row["prep_minutes"], distance)
        item = results.setdefault(row["restaurant_id"], {
            "id": row["restaurant_id"], "name": row["restaurant_name"], "city": row["city"],
            "cuisine": row["cuisine"], "rating": row["restaurant_rating"], "is_open": row["is_open"],
            "lat": row["lat"], "lng": row["lng"], "price_band": row["price_band"],
            "distance_km": round(distance, 3), "eta_minutes": minutes,
        })
        item["eta_minutes"] = min(item["eta_minutes"], minutes)
    ordered = sorted(results.values(), key=lambda r: (-r["rating"], r["eta_minutes"], r["id"]))
    return {"results": ordered[:limit], "total": len(ordered)}


# Broad food styles complement cuisine when a city has no menus of that cuisine.
FOOD_STYLES = (
    frozenset("dosa uttapam paratha bhature naan kulcha roti poori roll wrap".split()),
    frozenset("puri chaat bhaji dabeli pav samosa vada kachori".split()),
    frozenset("curry masala makhani kadai rogan gravy korma butter".split()),
    frozenset("rice biryani pulao khichdi".split()),
    frozenset("salad bowl sprouts".split()),
)


def similar_dishes(samples, candidates):
    """Rank only filtered local dishes. Never pad a short list with unrelated food."""
    if not samples:
        return []
    cuisines = {s["cuisine"] for s in samples}
    types = {s["veg_type"] for s in samples}
    spice = statistics.median(s["spice_level"] for s in samples)
    words = {w for s in samples for w in s["name"].split(" (")[0].casefold().split()}

    def styles(tokens):
        # Use the first matching style so seasoning words don't turn breads into curries.
        return next((group for group in FOOD_STYLES if group & tokens), None)

    style = styles(words)
    ranked = []
    for dish in candidates:
        name = dish["name"].split(" (")[0].casefold()
        tokens = set(name.split())
        cuisine = dish["restaurant"]["cuisine"]
        same_type = dish["veg_type"] in types
        if (cuisine == "Desserts") != ("Desserts" in cuisines):
            continue
        if "nonveg" not in types and dish["veg_type"] == "nonveg":
            continue
        shared = (tokens & words) - {"masala", "veg"}
        if same_type and (shared or (style and style == styles(tokens))):
            tier = 0
        elif cuisine in cuisines:
            tier = 1 if same_type else 2
        elif style and style == styles(tokens):
            tier = 2
        else:
            continue
        key = (tier, not shared, cuisine not in cuisines,
               abs(dish["spice_level"] - spice), -dish["rating"], dish["eta_minutes"], dish["id"])
        ranked.append((key, name, dish))

    options = {}
    best = min((key[0] for key, _, _ in ranked), default=None)
    for key, name, dish in sorted(ranked):
        if key[0] != best:
            break
        options.setdefault(name, dish)
        if len(options) == 3:
            break
    return list(options.values())


@router.get("/search")
def search(
    db: DB, user: User, q: str | None = None, city: City | None = None,
    cuisine: str | None = None, restaurant_id: str | None = None,
    diet: Diet | None = None, veg_type: Literal["veg", "egg", "nonveg"] | None = None,
    jain_friendly: bool | None = None,
    spice_level: Annotated[int | None, Query(ge=0, le=5)] = None,
    min_price: Annotated[int | None, Query(ge=0)] = None,
    max_price: Annotated[int | None, Query(ge=0)] = None,
    min_rating: Annotated[float | None, Query(ge=0, le=5)] = None,
    min_restaurant_rating: Annotated[float | None, Query(ge=0, le=5)] = None,
    max_prep_minutes: Annotated[int | None, Query(ge=0)] = None,
    max_eta_minutes: Annotated[int | None, Query(ge=0)] = None,
    max_distance_km: Annotated[float | None, Query(ge=0)] = None,
    exclude_allergens: Annotated[list[str] | None, Query()] = None,
    is_open: bool | None = True,
    limit: Annotated[int, Query(ge=1, le=300)] = 50,
    min_spice_level: Annotated[int | None, Query(ge=0, le=5)] = None,
    explain: bool = False,
):
    if min_price is not None and max_price is not None and min_price > max_price:
        raise HTTPException(422, "min_price must not exceed max_price")
    profile = profile_for(db, user["user_id"])
    city = city or profile["city"]
    lat, lng = location(profile, city)
    allergens = set(profile["allergens"]) | {a.strip().lower() for a in (exclude_allergens or [])}
    if not allergens <= ALLERGENS:
        raise HTTPException(422, "Unknown allergen")
    rows = db.execute(JOINED + " WHERE r.city=%s", (city,)).fetchall()
    term = (q or "").strip().casefold()
    diagnose = explain and is_open is True and bool(term)
    cap = min((n for n in (profile["budget"], max_price) if n is not None), default=None)
    results, candidates, samples = [], [], []
    # The deepest stage reached by any matching row explains why none survived.
    stages = ["missing", "venue", "closed", "diet", "allergen", "filters", "budget"]
    stage = 0
    conflicts = set()
    lowest_price = None
    for row in rows:
        match = not term or term == row["id"].casefold() or term in row["name"].casefold()
        if not match and not diagnose:
            continue
        if match:
            samples.append(row)
            stage = max(stage, 1)
        if restaurant_id and row["restaurant_id"] != restaurant_id:
            continue
        if match:
            stage = max(stage, 2)
        if is_open is not None and row["is_open"] != is_open:
            continue
        if match:
            stage = max(stage, 3)
        if not allowed(row, profile["diet"], ()) or not allowed(row, diet, ()):
            continue
        if veg_type and row["veg_type"] != veg_type:
            continue
        if jain_friendly is not None and row["jain_friendly"] != jain_friendly:
            continue
        if match:
            stage = max(stage, 4)
        blocked = allergens.intersection(row["allergens"])
        if blocked:
            if match:
                conflicts.update(blocked)
            continue
        if match:
            stage = max(stage, 5)
        if cuisine and cuisine.casefold() != row["cuisine"].casefold():
            continue
        if spice_level is not None and row["spice_level"] != spice_level:
            continue
        if min_spice_level is not None and row["spice_level"] < min_spice_level:
            continue
        if min_price is not None and row["price"] < min_price:
            continue
        if min_rating is not None and row["rating"] < min_rating:
            continue
        if min_restaurant_rating is not None and row["restaurant_rating"] < min_restaurant_rating:
            continue
        if max_prep_minutes is not None and row["prep_minutes"] > max_prep_minutes:
            continue
        distance = distance_km(lat, lng, row["lat"], row["lng"])
        if max_distance_km is not None and distance > max_distance_km:
            continue
        if max_eta_minutes is not None and eta(row["prep_minutes"], distance) > max_eta_minutes:
            continue
        if match:
            stage = max(stage, 6)
            if lowest_price is None or row["price"] < lowest_price:
                lowest_price = row["price"]
        if cap is not None and row["price"] > cap:
            continue
        (results if match else candidates).append(row)
    results = [dish_result(row, lat, lng) for row in results]
    results.sort(key=lambda d: (-d["rating"], d["eta_minutes"], d["id"]))
    response = {"results": results[:limit], "total": len(results)}
    if diagnose and not results:
        if not samples:
            # Only learn the food's attributes elsewhere. Never offer another city's dishes.
            samples = db.execute("""
                SELECT d.name, d.veg_type, d.spice_level, r.cuisine
                FROM dishes d JOIN restaurants r ON r.id=d.restaurant_id
                WHERE strpos(lower(d.name), %s)>0 OR lower(d.id)=%s
            """, (term, term)).fetchall()
        response["availability"] = {
            "reason": stages[stage], "city": city, "cap": cap,
            "lowest_price": lowest_price,
            "conflicts": sorted(conflicts) if stages[stage] == "allergen" else [],
            "alternatives": similar_dishes(samples, (dish_result(r, lat, lng) for r in candidates))[:limit],
        }
    return response


@router.get("/restaurants/{restaurant_id}/menu")
def menu(restaurant_id: str, db: DB, user: User,
         exclude_allergens: Annotated[list[str] | None, Query()] = None):
    restaurant = db.execute("SELECT * FROM restaurants WHERE id=%s", (restaurant_id,)).fetchone()
    if not restaurant:
        raise HTTPException(404, "Restaurant not found")
    profile = profile_for(db, user["user_id"])
    lat, lng = location(profile, restaurant["city"])
    rows = db.execute(JOINED + " WHERE r.id=%s ORDER BY d.id", (restaurant_id,)).fetchall()
    excluded = set(profile["allergens"]) | set(exclude_allergens or [])
    if not excluded <= ALLERGENS:
        raise HTTPException(422, "Unknown allergen")
    dishes = [
        dish_result(row, lat, lng) for row in rows
        if allowed(row, profile["diet"], excluded)
        and (profile["budget"] is None or row["price"] <= profile["budget"])
    ]
    return {"restaurant": restaurant, "dishes": dishes}


class ItemAdd(StrictModel):
    dish_id: str = Field(min_length=1, max_length=32)
    quantity: int = Field(default=1, ge=1, le=20, strict=True)


class Quantity(StrictModel):
    quantity: int = Field(ge=1, le=20, strict=True)


class Confirmation(StrictModel):
    confirmed: bool
    confirmation_id: str = Field(min_length=20, max_length=128)

    @field_validator("confirmed", mode="before")
    @classmethod
    def require_confirmation(cls, value):
        if value is not True:
            raise ValueError("Explicit confirmation is required")
        return value


class Checkout(Confirmation):
    request_id: UUID


def bump_cart(db, user_id):
    db.execute("UPDATE carts SET revision=revision+1 WHERE user_id=%s", (user_id,))


def lock_cart(db, user_id):
    db.execute("INSERT INTO carts (user_id) VALUES (%s) ON CONFLICT DO NOTHING", (user_id,))
    return db.execute("SELECT * FROM carts WHERE user_id=%s FOR UPDATE", (user_id,)).fetchone()


def restrict_cart(db, user_id, exclusions):
    """Only tighten restrictions. Invalidate outstanding previews on any change."""
    if not set(exclusions) <= ALLERGENS:
        raise HTTPException(422, "Unknown allergen")
    cart = lock_cart(db, user_id)
    combined = sorted(set(cart["excluded_allergens"]) | set(exclusions))
    if combined != cart["excluded_allergens"]:
        db.execute("UPDATE carts SET excluded_allergens=%s, revision=revision+1 WHERE user_id=%s",
                   (combined, user_id))


def build_group(db, user, group: Group):
    uid = user["user_id"]
    lock_cart(db, uid)
    if db.execute("SELECT 1 FROM cart_items WHERE user_id=%s", (uid,)).fetchone():
        raise HTTPException(409, "Start a group with an empty cart")
    restrict_cart(db, uid, {a for member in group.diners for a in member.allergens})
    profile = profile_for(db, uid, lock=True)
    rows = db.execute(JOINED + " WHERE r.city=%s AND r.is_open ORDER BY d.id", (profile["city"],)).fetchall()
    eligible = [d for d in rows if allowed(d, profile["diet"], profile["allergens"])]
    result = cheapest(eligible, group, allowed)
    if not result or (profile["budget"] is not None and result[0] > profile["budget"]):
        raise HTTPException(409, "No group match within the budget")
    _, ids = result
    venue = next(d["restaurant_id"] for d in eligible if d["id"] == ids[0])
    plan = {**group.model_dump(), "ids": ids}
    db.execute("UPDATE carts SET restaurant_id=%s, group_plan=%s, revision=revision+1 WHERE user_id=%s",
               (venue, Jsonb(plan), uid))
    for dish in ids:
        db.execute("INSERT INTO cart_items(user_id,dish_id,quantity) VALUES (%s,%s,1)", (uid, dish))
    return cart_snapshot(db, uid, validate=True)


def cart_snapshot(db, user_id, validate=False):
    profile = profile_for(db, user_id, lock=validate)
    rows = db.execute(
        """SELECT d.*, ci.quantity, r.is_open, r.lat, r.lng, r.city
           FROM cart_items ci JOIN dishes d ON d.id=ci.dish_id
           JOIN restaurants r ON r.id=d.restaurant_id WHERE ci.user_id=%s ORDER BY d.id"""
        + (" FOR SHARE OF d,r" if validate else ""), (user_id,),
    ).fetchall()
    if not rows:
        return {"items": [], "restaurant_id": None, "total": 0, "eta_minutes": None}
    restaurant_id = rows[0]["restaurant_id"]
    total = sum(r["price"] * r["quantity"] for r in rows)
    group = db.execute("SELECT group_plan FROM carts WHERE user_id=%s", (user_id,)).fetchone()["group_plan"]
    if validate:
        if group:
            by_id = {r["id"]: r for r in rows}
            if (set(by_id) != set(group["ids"]) or total > group["budget"]
                    or any(r["quantity"] != 1 for r in rows)
                    or any(not allowed(by_id[d], m["diet"], m["allergens"])
                           for d, m in zip(group["ids"], group["diners"], strict=True))):
                raise HTTPException(409, "Clear and rebuild this group to change the meals")
        if any(r["restaurant_id"] != restaurant_id for r in rows):
            raise HTTPException(409, "Cart must contain one restaurant")
        if any(not r["is_open"] for r in rows):
            raise HTTPException(409, "Restaurant is closed")
        if any(r["city"] != profile["city"] for r in rows):
            raise HTTPException(409, "Restaurant is outside the profile city")
        if any(not allowed(r, profile["diet"], profile["allergens"]) for r in rows):
            raise HTTPException(409, "Cart conflicts with dietary restrictions")
        if profile["budget"] is not None and total > profile["budget"]:
            raise HTTPException(409, "Cart exceeds profile budget")
    distance = distance_km(profile["lat"], profile["lng"], rows[0]["lat"], rows[0]["lng"])
    return {
        **({"group": group} if group else {}),
        "restaurant_id": restaurant_id,
        "items": [{"dish_id": r["id"], "name": r["name"], "unit_price": r["price"],
                   "quantity": r["quantity"]} for r in rows],
        "total": total, "eta_minutes": eta(max(r["prep_minutes"] for r in rows), distance),
    }


@router.get("/cart")
def get_cart(db: DB, user: User):
    return cart_snapshot(db, user["user_id"])


@router.post("/cart/items")
def add_item(body: ItemAdd, db: DB, user: AccessUser):
    user_id = user["user_id"]
    cart = lock_cart(db, user_id)
    dish = db.execute("SELECT restaurant_id FROM dishes WHERE id=%s", (body.dish_id,)).fetchone()
    if not dish:
        raise HTTPException(404, "Dish not found")
    if cart["restaurant_id"] and cart["restaurant_id"] != dish["restaurant_id"]:
        raise HTTPException(409, "Clear the cart before adding another restaurant")
    old = db.execute("SELECT quantity FROM cart_items WHERE user_id=%s AND dish_id=%s",
                     (user_id, body.dish_id)).fetchone()
    quantity = (old["quantity"] if old else 0) + body.quantity
    if quantity > 20:
        raise HTTPException(422, "Maximum quantity is 20")
    db.execute("UPDATE carts SET restaurant_id=%s WHERE user_id=%s", (dish["restaurant_id"], user_id))
    db.execute("""INSERT INTO cart_items (user_id,dish_id,quantity) VALUES (%s,%s,%s)
               ON CONFLICT (user_id,dish_id) DO UPDATE SET quantity=EXCLUDED.quantity""",
               (user_id, body.dish_id, quantity))
    bump_cart(db, user_id)
    return cart_snapshot(db, user_id, validate=True)


@router.put("/cart/items/{dish_id}")
def set_quantity(dish_id: str, body: Quantity, db: DB, user: AccessUser):
    user_id = user["user_id"]
    lock_cart(db, user_id)
    changed = db.execute("UPDATE cart_items SET quantity=%s WHERE user_id=%s AND dish_id=%s RETURNING dish_id",
                         (body.quantity, user_id, dish_id)).fetchone()
    if not changed:
        raise HTTPException(404, "Cart item not found")
    bump_cart(db, user_id)
    return cart_snapshot(db, user_id, validate=True)


@router.delete("/cart/items/{dish_id}")
def remove_item(dish_id: str, db: DB, user: AccessUser):
    user_id = user["user_id"]
    if lock_cart(db, user_id)["group_plan"]:
        raise HTTPException(409, "Clear and rebuild this group to change the meals")
    changed = db.execute("DELETE FROM cart_items WHERE user_id=%s AND dish_id=%s RETURNING dish_id",
                         (user_id, dish_id)).fetchone()
    if not changed:
        raise HTTPException(404, "Cart item not found")
    db.execute("""UPDATE carts SET restaurant_id=NULL, excluded_allergens='{}' WHERE user_id=%s
               AND NOT EXISTS (SELECT 1 FROM cart_items WHERE user_id=%s)""", (user_id, user_id))
    bump_cart(db, user_id)
    return cart_snapshot(db, user_id)


@router.delete("/cart")
def clear_cart(db: DB, user: AccessUser):
    user_id = user["user_id"]
    lock_cart(db, user_id)
    db.execute("DELETE FROM cart_items WHERE user_id=%s", (user_id,))
    db.execute("UPDATE carts SET restaurant_id=NULL, excluded_allergens='{}', group_plan=NULL WHERE user_id=%s", (user_id,))
    bump_cart(db, user_id)
    return cart_snapshot(db, user_id)


def order_detail(db, user_id, order_id, lock=False):
    row = db.execute("SELECT * FROM orders WHERE id=%s AND user_id=%s" + (" FOR UPDATE" if lock else ""),
                     (order_id, user_id)).fetchone()
    if not row:
        raise HTTPException(404, "Order not found")
    row["items"] = db.execute(
        "SELECT dish_id,name,unit_price,quantity FROM order_items WHERE order_id=%s ORDER BY dish_id",
        (order_id,),
    ).fetchall()
    row["events"] = db.execute(
        "SELECT status,created_at FROM order_events WHERE order_id=%s ORDER BY id", (order_id,),
    ).fetchall()
    return row


def validated_cart(db, user_id):
    cart = lock_cart(db, user_id)
    snapshot = cart_snapshot(db, user_id, validate=True)
    if not snapshot["items"] or not cart["restaurant_id"]:
        raise HTTPException(409, "Cart is empty")
    profile = profile_for(db, user_id, lock=True)
    relevant_profile = {key: profile[key] for key in (
        "address", "city", "diet", "allergens", "budget", "lat", "lng",
    )}
    payload = json.dumps(
        {"cart": snapshot, "profile": relevant_profile, "revision": cart["revision"]},
        sort_keys=True, separators=(",", ":"), allow_nan=False,
    ).encode()
    return cart, snapshot, profile, hashlib.sha256(payload).hexdigest()


def create_confirmation(db, user_id, cart, fingerprint, stage, expires_at=None):
    raw = new_token()
    expires_at = expires_at or datetime.now(timezone.utc) + timedelta(seconds=CONFIRMATION_SECONDS)
    db.execute(
        """INSERT INTO order_confirmations (token_hash,user_id,cart_revision,fingerprint,stage,expires_at)
           VALUES (%s,%s,%s,%s,%s,%s)""",
        (hash_token(raw), user_id, cart["revision"], fingerprint, stage, expires_at),
    )
    return raw


def check_confirmation(db, user_id, raw, cart, fingerprint):
    row = db.execute(
        """SELECT *, expires_at > clock_timestamp() AS valid FROM order_confirmations
           WHERE token_hash=%s AND user_id=%s FOR UPDATE""",
        (hash_token(raw), user_id),
    ).fetchone()
    if not row:
        raise HTTPException(404, "Confirmation not found")
    if row["consumed_at"] is not None:
        raise HTTPException(409, "Confirmation already used")
    if not row["valid"]:
        raise HTTPException(410, "Confirmation expired")
    if row["cart_revision"] != cart["revision"] or row["fingerprint"] != fingerprint:
        raise HTTPException(409, "Cart or profile changed. Preview again")
    return row


def consume_confirmation(db, raw):
    db.execute("UPDATE order_confirmations SET consumed_at=clock_timestamp() WHERE token_hash=%s",
               (hash_token(raw),))


@router.post("/orders/preview")
def preview_order(db: DB, user: AccessUser):
    user_id = user["user_id"]
    cart, snapshot, _, fingerprint = validated_cart(db, user_id)
    token = create_confirmation(db, user_id, cart, fingerprint, stage=1)
    return {
        "cart": snapshot, "confirmation_id": token, "expires_in": CONFIRMATION_SECONDS,
        "requires_second_confirmation": snapshot["total"] > SECOND_CONFIRMATION_THRESHOLD,
    }


@router.post("/orders/confirm")
def confirm_high_value_order(body: Confirmation, db: DB, user: AccessUser):
    user_id = user["user_id"]
    cart, snapshot, _, fingerprint = validated_cart(db, user_id)
    confirmation = check_confirmation(db, user_id, body.confirmation_id, cart, fingerprint)
    if snapshot["total"] <= SECOND_CONFIRMATION_THRESHOLD or confirmation["stage"] != 1:
        raise HTTPException(409, "Second confirmation is not available")
    consume_confirmation(db, body.confirmation_id)
    token = create_confirmation(db, user_id, cart, fingerprint, stage=2, expires_at=confirmation["expires_at"])
    return {"confirmation_id": token, "requires_second_confirmation": False}


@router.post("/orders", status_code=201)
def checkout(body: Checkout, db: DB, user: AccessUser):
    user_id = user["user_id"]
    cart, snapshot, profile, fingerprint = validated_cart(db, user_id)
    confirmation = check_confirmation(db, user_id, body.confirmation_id, cart, fingerprint)
    if snapshot["total"] > SECOND_CONFIRMATION_THRESHOLD and confirmation["stage"] != 2:
        raise HTTPException(409, "A second confirmation is required")
    if snapshot["total"] <= SECOND_CONFIRMATION_THRESHOLD and confirmation["stage"] != 1:
        raise HTTPException(409, "Invalid confirmation stage")
    existing = db.execute("SELECT id FROM orders WHERE user_id=%s AND request_id=%s",
                          (user_id, body.request_id)).fetchone()
    if existing:
        raise HTTPException(409, "Request ID already used")
    consume_confirmation(db, body.confirmation_id)
    order_id = uuid4()
    db.execute("""INSERT INTO orders (id,user_id,request_id,restaurant_id,status,total,address,city,lat,lng,eta_minutes)
               VALUES (%s,%s,%s,%s,'confirmed',%s,%s,%s,%s,%s,%s)""",
               (order_id, user_id, body.request_id, snapshot["restaurant_id"], snapshot["total"],
                profile["address"], profile["city"], profile["lat"], profile["lng"], snapshot["eta_minutes"]))
    for item in snapshot["items"]:
        db.execute("INSERT INTO order_items (order_id,dish_id,name,unit_price,quantity) VALUES (%s,%s,%s,%s,%s)",
                   (order_id, item["dish_id"], item["name"], item["unit_price"], item["quantity"]))
    db.execute("INSERT INTO order_events (order_id,status) VALUES (%s,'confirmed')", (order_id,))
    db.execute("DELETE FROM cart_items WHERE user_id=%s", (user_id,))
    db.execute("UPDATE carts SET restaurant_id=NULL, excluded_allergens='{}', group_plan=NULL WHERE user_id=%s", (user_id,))
    bump_cart(db, user_id)
    return order_detail(db, user_id, order_id)


@router.get("/orders")
def list_orders(db: DB, user: User):
    return db.execute("SELECT * FROM orders WHERE user_id=%s ORDER BY created_at DESC", (user["user_id"],)).fetchall()


@router.get("/orders/{order_id}")
def get_order(order_id: UUID, db: DB, user: User):
    return order_detail(db, user["user_id"], order_id)


@router.post("/orders/{order_id}/advance")
def advance_order(order_id: UUID, db: DB, user: AccessUser):
    row = order_detail(db, user["user_id"], order_id, lock=True)
    next_status = {"confirmed": "preparing", "preparing": "out_for_delivery", "out_for_delivery": "delivered"}
    if row["status"] not in next_status:
        raise HTTPException(409, "Order is in a terminal state")
    return change_status(db, user["user_id"], order_id, next_status[row["status"]])


def change_status(db, user_id, order_id, status):
    db.execute("UPDATE orders SET status=%s WHERE id=%s AND user_id=%s", (status, order_id, user_id))
    db.execute("INSERT INTO order_events (order_id,status) VALUES (%s,%s)", (order_id, status))
    return order_detail(db, user_id, order_id)


@router.post("/orders/{order_id}/cancel")
def cancel_order(order_id: UUID, db: DB, user: AccessUser):
    row = order_detail(db, user["user_id"], order_id, lock=True)
    if row["status"] not in ("confirmed", "preparing"):
        raise HTTPException(409, "Order can no longer be cancelled")
    return change_status(db, user["user_id"], order_id, "cancelled")
