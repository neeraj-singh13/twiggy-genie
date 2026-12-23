import re
from contextlib import asynccontextmanager
from datetime import datetime, timedelta, timezone
from typing import Literal
from uuid import UUID, uuid4

from fastapi import FastAPI, HTTPException
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import Field, SecretStr, field_validator

from app.core import AccessUser, ALLERGENS, CITY_CENTRES, City, DB, Diet, StrictModel, User
from app.security import hash_password, hash_token, new_token, verify_password

ACCESS_SECONDS = 86400
EVAL_SECONDS = 3600
app = FastAPI(title="Twiggy Genie")
dummy_hash = hash_password("unused dummy password")


class Credentials(StrictModel):
    email: str = Field(max_length=254)
    password: SecretStr

    @field_validator("email")
    @classmethod
    def validate_email(cls, value: str) -> str:
        value = value.strip().lower()
        if not re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+", value):
            raise ValueError("Invalid email address")
        return value

    @field_validator("password")
    @classmethod
    def validate_password_size(cls, value: SecretStr) -> SecretStr:
        if not 1 <= len(value.get_secret_value()) <= 128:
            raise ValueError("Password must contain 1 to 128 characters")
        return value


class Signup(Credentials):
    city: City = "Bengaluru"

    @field_validator("password")
    @classmethod
    def validate_signup_password(cls, value: SecretStr) -> SecretStr:
        if len(value.get_secret_value()) < 8:
            raise ValueError("Password must contain at least 8 characters")
        return value


class ProfileUpdate(StrictModel):
    address: str | None = Field(default=None, max_length=500)
    city: City | None = None
    diet: Diet | None = None
    allergens: list[str] | None = Field(default=None, max_length=7)
    budget: int | None = Field(default=None, gt=0, le=1000000)
    lat: float | None = Field(default=None, ge=-90, le=90, allow_inf_nan=False)
    lng: float | None = Field(default=None, ge=-180, le=180, allow_inf_nan=False)

    @field_validator("allergens")
    @classmethod
    def validate_allergens(cls, value):
        if value is None:
            return value
        normalized = [item.strip().lower() for item in value]
        if not set(normalized) <= ALLERGENS or len(set(normalized)) != len(normalized):
            raise ValueError("Allergens must be unique values from the dataset")
        return normalized


class Profile(StrictModel):
    user_id: UUID
    address: str | None
    city: City
    diet: Diet
    allergens: list[str]
    budget: int | None
    lat: float
    lng: float
    location_source: Literal["city_center", "custom"]


class Token(StrictModel):
    access_token: str
    token_type: Literal["bearer"] = "bearer"
    expires_in: int


@app.exception_handler(RequestValidationError)
async def validation_error_handler(request, exc):
    # Validation errors can otherwise echo submitted credentials.
    return JSONResponse(status_code=422, content={"detail": [
        {"loc": list(error["loc"]), "msg": error["msg"], "type": error["type"]}
        for error in exc.errors()
    ]})


def issue_token(conn, user_id, kind: str) -> Token:
    raw = new_token()
    seconds = ACCESS_SECONDS if kind == "access" else EVAL_SECONDS
    conn.execute(
        "INSERT INTO auth_tokens (token_hash, user_id, kind, expires_at) VALUES (%s,%s,%s,%s)",
        (hash_token(raw), user_id, kind, datetime.now(timezone.utc) + timedelta(seconds=seconds)),
    )
    return Token(access_token=raw, expires_in=seconds)


@app.post("/api/auth/signup", response_model=Token, status_code=201)
def signup(body: Signup, db: DB):
    user_id = uuid4()
    row = db.execute(
        "INSERT INTO users (id,email,password_hash) VALUES (%s,%s,%s) ON CONFLICT (email) DO NOTHING RETURNING id",
        (user_id, body.email, hash_password(body.password.get_secret_value())),
    ).fetchone()
    if not row:
        raise HTTPException(409, "Email already registered")
    lat, lng = CITY_CENTRES[body.city]
    db.execute(
        "INSERT INTO profiles (user_id,city,lat,lng,location_source) VALUES (%s,%s,%s,%s,'city_center')",
        (user_id, body.city, lat, lng),
    )
    return issue_token(db, user_id, "access")


@app.post("/api/auth/login", response_model=Token)
def login(body: Credentials, db: DB):
    row = db.execute("SELECT id,password_hash FROM users WHERE email=%s", (body.email,)).fetchone()
    valid = verify_password(body.password.get_secret_value(), row["password_hash"] if row else dummy_hash)
    if not row or not valid:
        raise HTTPException(401, "Invalid email or password")
    return issue_token(db, row["id"], "access")


@app.get("/api/profile", response_model=Profile)
def get_profile(db: DB, user: User):
    row = db.execute("SELECT * FROM profiles WHERE user_id=%s", (user["user_id"],)).fetchone()
    if not row:
        raise HTTPException(404, "Profile not found")
    return row


@app.put("/api/profile", response_model=Profile)
@app.patch("/api/profile", response_model=Profile)
def update_profile(body: ProfileUpdate, db: DB, user: AccessUser):
    row = db.execute("SELECT * FROM profiles WHERE user_id=%s FOR UPDATE", (user["user_id"],)).fetchone()
    if not row:
        raise HTTPException(404, "Profile not found")
    changes = body.model_dump(exclude_unset=True)
    for key in ("city", "diet", "allergens"):
        if key in changes and changes[key] is None:
            raise HTTPException(422, f"{key} cannot be null")
    if ("lat" in changes) != ("lng" in changes):
        raise HTTPException(422, "Provide both lat and lng")
    city = changes.get("city", row["city"])
    if "lat" in changes:
        if (changes["lat"] is None) != (changes["lng"] is None):
            raise HTTPException(422, "Provide both coordinates or clear both")
        if changes["lat"] is None:
            row["lat"], row["lng"] = CITY_CENTRES[city]
            row["location_source"] = "city_center"
        else:
            row["lat"], row["lng"] = changes["lat"], changes["lng"]
            row["location_source"] = "custom"
    elif city != row["city"]:
        row["lat"], row["lng"] = CITY_CENTRES[city]
        row["location_source"] = "city_center"
    if city != row["city"] and "address" not in changes:
        row["address"] = None
    for key in ("address", "city", "diet", "allergens", "budget"):
        if key in changes:
            row[key] = changes[key]
    return db.execute(
        """UPDATE profiles SET address=%s,city=%s,diet=%s,allergens=%s,budget=%s,
           lat=%s,lng=%s,location_source=%s WHERE user_id=%s RETURNING *""",
        (row["address"], row["city"], row["diet"], row["allergens"], row["budget"],
         row["lat"], row["lng"], row["location_source"], user["user_id"]),
    ).fetchone()


@app.post("/api/eval/token", response_model=Token)
def eval_token(db: DB, user: AccessUser):
    return issue_token(db, user["user_id"], "eval")


from app.commerce import router as commerce_router
from app.genie_api import router as genie_router
from app.mcp_server import mcp, mcp_app

app.include_router(commerce_router)
app.include_router(genie_router)


@asynccontextmanager
async def mcp_lifespan(application):
    async with mcp.session_manager.run():
        yield


app.router.lifespan_context = mcp_lifespan
app.mount("/", mcp_app)
