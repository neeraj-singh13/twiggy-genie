import os
from pathlib import Path
from uuid import uuid4

import psycopg
import pytest
from dotenv import load_dotenv
from fastapi.testclient import TestClient
from psycopg import sql
from psycopg.conninfo import make_conninfo
from psycopg.rows import dict_row

from app.core import get_db
from app.main import app

ROOT = Path(__file__).resolve().parent.parent


@pytest.fixture(autouse=True)
def local_planner_by_default(monkeypatch):
    # Tests should never make paid model requests through a developer's .env.
    monkeypatch.setenv("GENIE_USE_LLM", "0")


@pytest.fixture
def database():
    load_dotenv(ROOT / ".env")
    url = os.environ.get("DATABASE_URL")
    if not url:
        pytest.skip("DATABASE_URL is not configured")
    schema = "test_api_" + uuid4().hex
    test_url = make_conninfo(url, options=f"-csearch_path={schema}")
    with psycopg.connect(url, autocommit=True) as admin:
        admin.execute(sql.SQL("CREATE SCHEMA {}").format(sql.Identifier(schema)))
        try:
            with psycopg.connect(test_url) as conn:
                conn.execute((ROOT / "schema.sql").read_text(encoding="utf-8"))

            def test_db():
                with psycopg.connect(test_url, row_factory=dict_row) as conn:
                    yield conn

            app.dependency_overrides[get_db] = test_db
            client = TestClient(app)
            try:
                yield client, test_url
            finally:
                client.close()
        finally:
            app.dependency_overrides.pop(get_db, None)
            admin.execute(sql.SQL("DROP SCHEMA {} CASCADE").format(sql.Identifier(schema)))
