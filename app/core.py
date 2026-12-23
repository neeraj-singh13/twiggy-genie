import os
from pathlib import Path
from typing import Annotated, Literal

import psycopg
from dotenv import load_dotenv
from fastapi import Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel, ConfigDict
from psycopg.rows import dict_row

from app.security import hash_token

load_dotenv(Path(__file__).resolve().parent.parent / ".env")

City = Literal["Bengaluru", "Mumbai", "Delhi", "Hyderabad", "Chennai", "Pune"]
Diet = Literal["unspecified", "veg", "nonveg", "jain", "eggetarian"]
ALLERGENS = {"dairy", "egg", "gluten", "peanut", "shellfish", "soy", "tree_nut"}
# Approximate city centres, used until the user supplies coordinates.
CITY_CENTRES = {
    "Bengaluru": (12.9716, 77.5946),
    "Mumbai": (19.0760, 72.8777),
    "Delhi": (28.6139, 77.2090),
    "Hyderabad": (17.3850, 78.4867),
    "Chennai": (13.0827, 80.2707),
    "Pune": (18.5204, 73.8567),
}
bearer = HTTPBearer(auto_error=False)


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


def get_db():
    url = os.environ.get("DATABASE_URL")
    if not url:
        raise RuntimeError("DATABASE_URL is not configured")
    with psycopg.connect(url, row_factory=dict_row) as conn:
        yield conn


# Finish the transaction before sending a token or acknowledging a write.
DB = Annotated[psycopg.Connection, Depends(get_db, scope="function")]


def current_user(db: DB, credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)]):
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise HTTPException(401, "Authentication required", headers={"WWW-Authenticate": "Bearer"})
    row = db.execute(
        "SELECT user_id, kind FROM auth_tokens WHERE token_hash=%s AND expires_at > now()",
        (hash_token(credentials.credentials),),
    ).fetchone()
    if not row:
        raise HTTPException(401, "Invalid or expired token", headers={"WWW-Authenticate": "Bearer"})
    return row


User = Annotated[dict, Depends(current_user)]


def access_user(user: User):
    if user["kind"] != "access":
        raise HTTPException(403, "Access token required")
    return user


AccessUser = Annotated[dict, Depends(access_user)]


