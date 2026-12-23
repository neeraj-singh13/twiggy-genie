"""Apply the schema and upsert the dataset using DATABASE_URL from .env."""

import json
import os
from collections import Counter
from pathlib import Path

import psycopg
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent


def load_dataset(root: Path = ROOT) -> tuple[list[dict], list[dict]]:
    restaurants = json.loads((root / "restaurants.json").read_text(encoding="utf-8-sig"))
    dishes = json.loads((root / "dishes.json").read_text(encoding="utf-8-sig"))
    restaurant_ids = {row["id"] for row in restaurants}
    dish_ids = {row["id"] for row in dishes}
    if len(restaurants) != 120 or len(restaurant_ids) != 120:
        raise ValueError("Expected 120 restaurants with unique IDs")
    if len(dishes) != 3000 or len(dish_ids) != 3000:
        raise ValueError("Expected 3,000 dishes with unique IDs")
    if Counter(row["restaurant_id"] for row in dishes) != Counter({key: 25 for key in restaurant_ids}):
        raise ValueError("Expected 25 dishes per restaurant and no orphan dishes")
    return restaurants, dishes


def apply_seed(conn: psycopg.Connection, restaurants: list[dict], dishes: list[dict]) -> tuple[int, int]:
    conn.execute((ROOT / "schema.sql").read_text(encoding="utf-8"))
    with conn.cursor() as cursor:
        cursor.executemany(
            """INSERT INTO restaurants
               (id, name, city, cuisine, description, lat, lng, rating, open_hours, is_open, price_band)
               VALUES (%(id)s, %(name)s, %(city)s, %(cuisine)s, %(description)s, %(lat)s, %(lng)s,
                       %(rating)s, %(open_hours)s, %(is_open)s, %(price_band)s)
               ON CONFLICT (id) DO UPDATE SET
               name=EXCLUDED.name, city=EXCLUDED.city, cuisine=EXCLUDED.cuisine,
               description=EXCLUDED.description, lat=EXCLUDED.lat, lng=EXCLUDED.lng,
               rating=EXCLUDED.rating, open_hours=EXCLUDED.open_hours,
               is_open=EXCLUDED.is_open, price_band=EXCLUDED.price_band""",
            restaurants,
        )
        cursor.executemany(
            """INSERT INTO dishes
               (id, restaurant_id, name, veg_type, jain_friendly, spice_level, allergens, price, prep_minutes, rating)
               VALUES (%(id)s, %(restaurant_id)s, %(name)s, %(veg_type)s, %(jain_friendly)s,
                       %(spice_level)s, %(allergens)s, %(price)s, %(prep_minutes)s, %(rating)s)
               ON CONFLICT (id) DO UPDATE SET
               restaurant_id=EXCLUDED.restaurant_id, name=EXCLUDED.name, veg_type=EXCLUDED.veg_type,
               jain_friendly=EXCLUDED.jain_friendly, spice_level=EXCLUDED.spice_level,
               allergens=EXCLUDED.allergens, price=EXCLUDED.price,
               prep_minutes=EXCLUDED.prep_minutes, rating=EXCLUDED.rating""",
            dishes,
        )
    restaurant_ids = {row[0] for row in conn.execute("SELECT id FROM restaurants")}
    dish_ids = {row[0] for row in conn.execute("SELECT id FROM dishes")}
    if restaurant_ids != {row["id"] for row in restaurants} or dish_ids != {row["id"] for row in dishes}:
        raise ValueError("Database IDs differ from the dataset; no rows were deleted")
    return len(restaurant_ids), len(dish_ids)


def main() -> None:
    load_dotenv(ROOT / ".env")
    url = os.environ.get("DATABASE_URL")
    if not url:
        raise SystemExit("Set DATABASE_URL in .env or the environment")
    restaurants, dishes = load_dataset()
    with psycopg.connect(url) as conn:
        restaurant_count, dish_count = apply_seed(conn, restaurants, dishes)
    print(f"Verified {restaurant_count} restaurants and {dish_count} dishes. All IDs preserved.")


if __name__ == "__main__":
    main()
