import os
import uuid
from collections import Counter

import psycopg
import pytest
from dotenv import load_dotenv
from psycopg import sql

from seed import ROOT, apply_seed, load_dataset


def test_dataset_ids_and_relationships():
    restaurants, dishes = load_dataset()
    assert {r["id"] for r in restaurants} == {f"R{i:03}" for i in range(1, 121)}
    assert {d["id"] for d in dishes} == {f"D{i:04}" for i in range(1, 3001)}
    assert Counter(d["restaurant_id"] for d in dishes) == Counter({r["id"]: 25 for r in restaurants})
    assert min(d["spice_level"] for d in dishes) == 0


def test_postgres_seed_is_repeatable():
    load_dotenv(ROOT / ".env")
    url = os.environ.get("DATABASE_URL")
    if not url:
        pytest.skip("DATABASE_URL is not configured")
    restaurants, dishes = load_dataset()
    # The schema and all test rows are rolled back together.
    with psycopg.connect(url) as conn:
        try:
            schema = sql.Identifier("test_seed_" + uuid.uuid4().hex)
            conn.execute(sql.SQL("CREATE SCHEMA {}").format(schema))
            conn.execute(sql.SQL("SET LOCAL search_path TO {}").format(schema))
            assert apply_seed(conn, restaurants, dishes) == (120, 3000)
            assert apply_seed(conn, restaurants, dishes) == (120, 3000)
            assert conn.execute("SELECT count(*) FROM dishes d LEFT JOIN restaurants r ON r.id=d.restaurant_id WHERE r.id IS NULL").fetchone()[0] == 0
        finally:
            conn.rollback()
