CREATE TABLE IF NOT EXISTS restaurants (
    id text PRIMARY KEY,
    name text NOT NULL,
    city text NOT NULL,
    cuisine text NOT NULL,
    description text NOT NULL,
    lat double precision NOT NULL CHECK (lat BETWEEN -90 AND 90),
    lng double precision NOT NULL CHECK (lng BETWEEN -180 AND 180),
    rating numeric(2,1) NOT NULL CHECK (rating BETWEEN 0 AND 5),
    open_hours text NOT NULL,
    is_open boolean NOT NULL,
    price_band smallint NOT NULL CHECK (price_band BETWEEN 1 AND 4)
);

CREATE TABLE IF NOT EXISTS dishes (
    id text PRIMARY KEY,
    restaurant_id text NOT NULL REFERENCES restaurants(id),
    name text NOT NULL,
    veg_type text NOT NULL CHECK (veg_type IN ('veg', 'egg', 'nonveg')),
    jain_friendly boolean NOT NULL,
    spice_level smallint NOT NULL CHECK (spice_level BETWEEN 0 AND 5),
    allergens text[] NOT NULL,
    price integer NOT NULL CHECK (price >= 0),
    prep_minutes integer NOT NULL CHECK (prep_minutes >= 0),
    rating numeric(2,1) NOT NULL CHECK (rating BETWEEN 0 AND 5)
);

CREATE INDEX IF NOT EXISTS dishes_restaurant_id_idx ON dishes (restaurant_id);
CREATE INDEX IF NOT EXISTS restaurants_city_idx ON restaurants (city);

CREATE TABLE IF NOT EXISTS users (
    id uuid PRIMARY KEY,
    email text NOT NULL UNIQUE,
    password_hash text NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS profiles (
    user_id uuid PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,
    address text,
    city text NOT NULL CHECK (city IN ('Bengaluru','Mumbai','Delhi','Hyderabad','Chennai','Pune')),
    diet text NOT NULL DEFAULT 'unspecified'
        CHECK (diet IN ('unspecified','veg','nonveg','jain','eggetarian')),
    allergens text[] NOT NULL DEFAULT '{}',
    budget integer CHECK (budget > 0),
    lat double precision NOT NULL CHECK (lat BETWEEN -90 AND 90),
    lng double precision NOT NULL CHECK (lng BETWEEN -180 AND 180),
    location_source text NOT NULL CHECK (location_source IN ('city_center','custom'))
);

CREATE TABLE IF NOT EXISTS auth_tokens (
    token_hash text PRIMARY KEY,
    user_id uuid NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    kind text NOT NULL CHECK (kind IN ('access','eval')),
    expires_at timestamptz NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS auth_tokens_user_id_idx ON auth_tokens (user_id);

CREATE TABLE IF NOT EXISTS carts (
    user_id uuid PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,
    restaurant_id text REFERENCES restaurants(id),
    revision bigint NOT NULL DEFAULT 0
);
ALTER TABLE carts ADD COLUMN IF NOT EXISTS revision bigint NOT NULL DEFAULT 0;
ALTER TABLE carts ADD COLUMN IF NOT EXISTS excluded_allergens text[] NOT NULL DEFAULT '{}';
ALTER TABLE carts ADD COLUMN IF NOT EXISTS group_plan jsonb;
CREATE TABLE IF NOT EXISTS cart_items (
    user_id uuid NOT NULL REFERENCES carts(user_id) ON DELETE CASCADE,
    dish_id text NOT NULL REFERENCES dishes(id),
    quantity integer NOT NULL CHECK (quantity BETWEEN 1 AND 20),
    PRIMARY KEY (user_id, dish_id)
);
CREATE TABLE IF NOT EXISTS orders (
    id uuid PRIMARY KEY,
    user_id uuid NOT NULL REFERENCES users(id),
    request_id uuid NOT NULL,
    restaurant_id text NOT NULL REFERENCES restaurants(id),
    status text NOT NULL CHECK (status IN ('confirmed','preparing','out_for_delivery','delivered','cancelled')),
    total integer NOT NULL CHECK (total >= 0),
    address text,
    city text NOT NULL,
    lat double precision NOT NULL,
    lng double precision NOT NULL,
    eta_minutes integer NOT NULL CHECK (eta_minutes >= 0),
    created_at timestamptz NOT NULL DEFAULT now(),
    UNIQUE (user_id, request_id)
);
CREATE TABLE IF NOT EXISTS order_items (
    order_id uuid NOT NULL REFERENCES orders(id) ON DELETE CASCADE,
    dish_id text NOT NULL REFERENCES dishes(id),
    name text NOT NULL,
    unit_price integer NOT NULL CHECK (unit_price >= 0),
    quantity integer NOT NULL CHECK (quantity BETWEEN 1 AND 20),
    PRIMARY KEY (order_id, dish_id)
);
CREATE TABLE IF NOT EXISTS order_events (
    id bigserial PRIMARY KEY,
    order_id uuid NOT NULL REFERENCES orders(id) ON DELETE CASCADE,
    status text NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS orders_user_id_idx ON orders (user_id, created_at DESC);

CREATE TABLE IF NOT EXISTS order_confirmations (
    token_hash text PRIMARY KEY,
    user_id uuid NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    cart_revision bigint NOT NULL,
    fingerprint text NOT NULL,
    stage smallint NOT NULL CHECK (stage IN (1,2)),
    expires_at timestamptz NOT NULL,
    consumed_at timestamptz
);
CREATE INDEX IF NOT EXISTS order_confirmations_user_idx ON order_confirmations (user_id);
