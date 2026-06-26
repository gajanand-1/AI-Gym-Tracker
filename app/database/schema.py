"""
app/database/schema.py
─────────────────────────────────────────────
All DDL statements for the 9-table SQLite schema.
Imported by migrations.py — never run directly.
"""

# ── Table definitions ─────────────────────────────────────────────────────────

CREATE_TABLES: list[str] = [

    # 1. Users — multi-user ready, MVP uses user_id=1
    """
    CREATE TABLE IF NOT EXISTS users (
        id              INTEGER PRIMARY KEY AUTOINCREMENT,
        name            TEXT    NOT NULL DEFAULT 'User',
        email           TEXT,
        height_cm       REAL,
        age             INTEGER,
        gender          TEXT,
        activity_level  TEXT,
        created_at      TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )
    """,

    # 2. Daily nutrition goals
    """
    CREATE TABLE IF NOT EXISTS daily_goals (
        id          INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id     INTEGER REFERENCES users(id) ON DELETE CASCADE,
        calories    REAL    DEFAULT 2000,
        protein_g   REAL    DEFAULT 150,
        carbs_g     REAL    DEFAULT 250,
        fat_g       REAL    DEFAULT 65,
        fiber_g     REAL    DEFAULT 30,
        water_ml    REAL    DEFAULT 3000,
        updated_at  TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )
    """,

    # 3. Meal sessions (one row per meal event)
    """
    CREATE TABLE IF NOT EXISTS meals (
        id              INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id         INTEGER REFERENCES users(id) ON DELETE CASCADE,
        meal_type       TEXT    NOT NULL DEFAULT 'snack',
        logged_at       TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        image_path      TEXT,
        notes           TEXT,
        total_calories  REAL    DEFAULT 0,
        total_protein   REAL    DEFAULT 0,
        total_carbs     REAL    DEFAULT 0,
        total_fat       REAL    DEFAULT 0,
        total_fiber     REAL    DEFAULT 0
    )
    """,

    # 4. Individual food items within a meal
    """
    CREATE TABLE IF NOT EXISTS meal_items (
        id                INTEGER PRIMARY KEY AUTOINCREMENT,
        meal_id           INTEGER REFERENCES meals(id) ON DELETE CASCADE,
        food_name         TEXT    NOT NULL,
        quantity_g        REAL,
        quantity_desc     TEXT,
        calories          REAL    DEFAULT 0,
        protein_g         REAL    DEFAULT 0,
        carbs_g           REAL    DEFAULT 0,
        fat_g             REAL    DEFAULT 0,
        fiber_g           REAL    DEFAULT 0,
        sodium_mg         REAL    DEFAULT 0,
        nutrition_source  TEXT    DEFAULT 'USDA',
        confidence        REAL    DEFAULT 1.0,
        source            TEXT    DEFAULT 'text'
    )
    """,

    # 5. Water intake logs
    """
    CREATE TABLE IF NOT EXISTS water_logs (
        id          INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id     INTEGER REFERENCES users(id) ON DELETE CASCADE,
        amount_ml   REAL    NOT NULL,
        logged_at   TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )
    """,

    # 6. Daily weight measurements
    """
    CREATE TABLE IF NOT EXISTS weight_logs (
        id          INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id     INTEGER REFERENCES users(id) ON DELETE CASCADE,
        date        DATE    NOT NULL,
        weight_kg   REAL    NOT NULL,
        notes       TEXT,
        created_at  TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        UNIQUE(user_id, date)
    )
    """,

    # 7. Weight goals
    """
    CREATE TABLE IF NOT EXISTS weight_goals (
        id               INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id          INTEGER REFERENCES users(id) ON DELETE CASCADE,
        starting_weight  REAL,
        target_weight    REAL,
        goal_type        TEXT    DEFAULT 'loss',
        target_date      DATE,
        created_at       TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )
    """,

    # 8. Pre-computed daily summary (cache; rebuilt on demand)
    """
    CREATE TABLE IF NOT EXISTS daily_summary (
        id              INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id         INTEGER REFERENCES users(id) ON DELETE CASCADE,
        date            DATE    NOT NULL,
        total_calories  REAL    DEFAULT 0,
        total_protein   REAL    DEFAULT 0,
        total_carbs     REAL    DEFAULT 0,
        total_fat       REAL    DEFAULT 0,
        total_fiber     REAL    DEFAULT 0,
        total_water_ml  REAL    DEFAULT 0,
        UNIQUE(user_id, date)
    )
    """,

    # 9. Conversation history for AI memory
    """
    CREATE TABLE IF NOT EXISTS conversations (
        id          INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id     INTEGER REFERENCES users(id) ON DELETE CASCADE,
        session_id  TEXT    NOT NULL,
        role        TEXT    NOT NULL,
        content     TEXT    NOT NULL,
        created_at  TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )
    """,
]


# ── Performance indexes ───────────────────────────────────────────────────────

CREATE_INDEXES: list[str] = [
    "CREATE INDEX IF NOT EXISTS idx_meals_user_date     ON meals(user_id, logged_at)",
    "CREATE INDEX IF NOT EXISTS idx_meal_items_meal     ON meal_items(meal_id)",
    "CREATE INDEX IF NOT EXISTS idx_water_user_date     ON water_logs(user_id, logged_at)",
    "CREATE INDEX IF NOT EXISTS idx_weight_user_date    ON weight_logs(user_id, date)",
    "CREATE INDEX IF NOT EXISTS idx_summary_user_date   ON daily_summary(user_id, date)",
    "CREATE INDEX IF NOT EXISTS idx_conv_session        ON conversations(user_id, session_id)",
]


# ── Seed data (default user + goals) ─────────────────────────────────────────

SEED_DATA: list[str] = [
    # Insert default user only if table is empty
    """
    INSERT OR IGNORE INTO users (id, name) VALUES (1, 'User')
    """,
    # Insert default daily goals for user_id=1
    """
    INSERT OR IGNORE INTO daily_goals (user_id, calories, protein_g, carbs_g, fat_g, fiber_g, water_ml)
    SELECT 1, 2000, 150, 250, 65, 30, 3000
    WHERE NOT EXISTS (SELECT 1 FROM daily_goals WHERE user_id = 1)
    """,
]
