"""
db.py — PostgreSQL database layer for StockPulse
Creates the tables on first run and exposes helper functions.
"""

import os
import psycopg2
from psycopg2.extras import RealDictCursor
from dotenv import load_dotenv

load_dotenv()

# ── Connection ────────────────────────────────────────────────────────────────
def get_conn():
    """Return a new psycopg2 connection using DATABASE_URL or individual env vars."""
    db_url = os.getenv("DATABASE_URL")
    if db_url:
        return psycopg2.connect(db_url, cursor_factory=RealDictCursor)
    return psycopg2.connect(
        host     = os.getenv("DB_HOST", "localhost"),
        port     = int(os.getenv("DB_PORT", 5432)),
        dbname   = os.getenv("DB_NAME", "stockpulse"),
        user     = os.getenv("DB_USER", "postgres"),
        password = os.getenv("DB_PASSWORD", ""),
        cursor_factory=RealDictCursor,
    )


# ── Schema ────────────────────────────────────────────────────────────────────
SCHEMA = """
CREATE TABLE IF NOT EXISTS tracker_configs (
    id              SERIAL PRIMARY KEY,
    company_name    TEXT    NOT NULL,
    stock_symbol    TEXT    NOT NULL,          -- Alpha Vantage symbol
    ticker_symbol   TEXT    NOT NULL,          -- yfinance / Yahoo symbol
    email           TEXT    NOT NULL,
    lower_limit     NUMERIC NOT NULL,
    upper_limit     NUMERIC NOT NULL,
    is_active       BOOLEAN NOT NULL DEFAULT TRUE,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at      TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS alert_logs (
    id              SERIAL PRIMARY KEY,
    config_id       INTEGER REFERENCES tracker_configs(id) ON DELETE SET NULL,
    company_name    TEXT,
    stock_symbol    TEXT,
    change_pct      NUMERIC,
    direction       TEXT,
    alert_sent      BOOLEAN,
    alert_reason    TEXT,
    today_close     NUMERIC,
    yesterday_close NUMERIC,
    checked_at      TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
"""


def init_db():
    """Create tables if they don't exist yet."""
    with get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute(SCHEMA)
        conn.commit()


# ── CRUD helpers ──────────────────────────────────────────────────────────────
def upsert_config(company_name, stock_symbol, ticker_symbol, email,
                  lower_limit, upper_limit):
    """
    Insert a new tracker config, or update limits/ticker if the same
    (company_name + stock_symbol + email) combo already exists.
    Returns the row id.
    """
    sql = """
    INSERT INTO tracker_configs
        (company_name, stock_symbol, ticker_symbol, email, lower_limit, upper_limit)
    VALUES (%s, %s, %s, %s, %s, %s)
    ON CONFLICT DO NOTHING
    RETURNING id;
    """
    # Simple approach: always insert (allows multiple configs per stock).
    # Change ON CONFLICT DO NOTHING to an ON CONFLICT UPDATE if you prefer upsert.
    with get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute(sql, (company_name, stock_symbol, ticker_symbol,
                              email, lower_limit, upper_limit))
            row = cur.fetchone()
            if row is None:
                # Row already existed — fetch its id
                cur.execute(
                    """SELECT id FROM tracker_configs
                       WHERE company_name=%s AND stock_symbol=%s AND email=%s
                       ORDER BY created_at DESC LIMIT 1""",
                    (company_name, stock_symbol, email),
                )
                row = cur.fetchone()
        conn.commit()
    return row["id"] if row else None


def get_active_configs():
    """Return all active tracker configs."""
    with get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT * FROM tracker_configs WHERE is_active = TRUE ORDER BY id")
            return cur.fetchall()


def log_alert(config_id, company_name, stock_symbol, change_pct, direction,
              alert_sent, alert_reason, today_close, yesterday_close):
    """Append a row to alert_logs."""
    sql = """
    INSERT INTO alert_logs
        (config_id, company_name, stock_symbol, change_pct, direction,
         alert_sent, alert_reason, today_close, yesterday_close)
    VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
    """
    with get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute(sql, (config_id, company_name, stock_symbol,
                              change_pct, direction, alert_sent, alert_reason,
                              today_close, yesterday_close))
        conn.commit()


def get_recent_logs(limit=50):
    """Return the most recent alert log rows."""
    with get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT * FROM alert_logs ORDER BY checked_at DESC LIMIT %s",
                (limit,),
            )
            return cur.fetchall()