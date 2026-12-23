import os
from pathlib import Path

import psycopg
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent


def main():
    load_dotenv(ROOT / ".env")
    url = os.environ.get("DATABASE_URL")
    if not url:
        raise SystemExit("Set DATABASE_URL in .env or the environment")
    with psycopg.connect(url) as conn:
        conn.execute((ROOT / "schema.sql").read_text(encoding="utf-8"))
    print("Schema applied.")


if __name__ == "__main__":
    main()
