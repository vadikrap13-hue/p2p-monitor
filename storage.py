import sqlite3
import os
import logging

logger = logging.getLogger(__name__)

DB_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data")
DB_PATH = os.path.join(DB_DIR, "p2p_data.db")


def _connect():
    conn = sqlite3.connect(DB_PATH, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    os.makedirs(DB_DIR, exist_ok=True)
    conn = _connect()
    conn.executescript("""
        CREATE TABLE IF NOT EXISTS snapshots (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            ts TEXT NOT NULL,
            rank INTEGER NOT NULL,
            price REAL NOT NULL,
            advertiser TEXT NOT NULL,
            min_amount REAL,
            max_amount REAL,
            bank TEXT,
            remark TEXT,
            tags TEXT
        );

        CREATE TABLE IF NOT EXISTS hourly_stats (
            hour_start TEXT NOT NULL UNIQUE,
            best_price REAL NOT NULL,
            best_advertiser TEXT NOT NULL,
            avg_price REAL NOT NULL,
            sample_count INTEGER NOT NULL
        );

        CREATE TABLE IF NOT EXISTS daily_patterns (
            day_of_week INTEGER NOT NULL,
            hour INTEGER NOT NULL,
            avg_best_price REAL NOT NULL,
            sample_count INTEGER NOT NULL,
            PRIMARY KEY (day_of_week, hour)
        );

        CREATE INDEX IF NOT EXISTS idx_snapshots_ts ON snapshots(ts);
    """)
    conn.commit()
    conn.close()
    logger.info("Database initialized at %s", DB_PATH)


def save_snapshot(ts_iso, offers):
    conn = _connect()
    try:
        cursor = conn.cursor()
        rows = []
        for rank, o in enumerate(offers, 1):
            bank = _get_bank_name(o["trade_methods"])
            rows.append((
                ts_iso, rank, o["price"], o["advertiser"],
                o["min_amount"], o["max_amount"],
                bank, o["remark"], o.get("tags", ""),
            ))
        cursor.executemany(
            "INSERT INTO snapshots (ts, rank, price, advertiser, min_amount, max_amount, bank, remark, tags) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            rows,
        )
        conn.commit()
        logger.info("Saved snapshot %s with %d offers", ts_iso, len(rows))
    finally:
        conn.close()


def get_latest_snapshot():
    conn = _connect()
    try:
        cursor = conn.cursor()
        cursor.execute(
            "SELECT DISTINCT ts FROM snapshots ORDER BY ts DESC LIMIT 1"
        )
        row = cursor.fetchone()
        if not row:
            return None, []
        ts = row["ts"]
        cursor.execute(
            "SELECT * FROM snapshots WHERE ts = ? ORDER BY rank",
            (ts,),
        )
        offers = [dict(r) for r in cursor.fetchall()]
        return ts, offers
    finally:
        conn.close()


def get_hourly_stats_last_n(n):
    conn = _connect()
    try:
        cursor = conn.cursor()
        cursor.execute("""
            SELECT * FROM hourly_stats
            ORDER BY hour_start DESC
            LIMIT ?
        """, (n,))
        return [dict(r) for r in cursor.fetchall()]
    finally:
        conn.close()


def get_hourly_stats_since(start_iso):
    conn = _connect()
    try:
        cursor = conn.cursor()
        cursor.execute("""
            SELECT * FROM hourly_stats
            WHERE hour_start >= ?
            ORDER BY hour_start ASC
        """, (start_iso,))
        return [dict(r) for r in cursor.fetchall()]
    finally:
        conn.close()


def update_hourly_stats(hour_start_iso, best_price, best_advertiser, avg_price, sample_count):
    conn = _connect()
    try:
        cursor = conn.cursor()
        cursor.execute("""
            INSERT INTO hourly_stats (hour_start, best_price, best_advertiser, avg_price, sample_count)
            VALUES (?, ?, ?, ?, ?)
            ON CONFLICT(hour_start) DO UPDATE SET
                best_price = excluded.best_price,
                best_advertiser = excluded.best_advertiser,
                avg_price = excluded.avg_price,
                sample_count = excluded.sample_count
        """, (hour_start_iso, best_price, best_advertiser, avg_price, sample_count))
        conn.commit()
    finally:
        conn.close()


def update_daily_pattern(day_of_week, hour, best_price):
    conn = _connect()
    try:
        cursor = conn.cursor()
        cursor.execute("""
            INSERT INTO daily_patterns (day_of_week, hour, avg_best_price, sample_count)
            VALUES (?, ?, ?, 1)
            ON CONFLICT(day_of_week, hour) DO UPDATE SET
                avg_best_price = (avg_best_price * sample_count + ?) / (sample_count + 1),
                sample_count = sample_count + 1
        """, (day_of_week, hour, best_price, best_price))
        conn.commit()
    finally:
        conn.close()


def get_snapshots_since(since_iso):
    conn = _connect()
    try:
        cursor = conn.cursor()
        cursor.execute(
            "SELECT * FROM snapshots WHERE ts >= ? ORDER BY ts ASC, rank ASC",
            (since_iso,),
        )
        return [dict(r) for r in cursor.fetchall()]
    finally:
        conn.close()


def get_best_pattern(min_samples=3):
    conn = _connect()
    try:
        cursor = conn.cursor()
        cursor.execute("""
            SELECT day_of_week, hour, avg_best_price, sample_count
            FROM daily_patterns
            WHERE sample_count >= ?
            ORDER BY avg_best_price DESC
            LIMIT 1
        """, (min_samples,))
        row = cursor.fetchone()
        return dict(row) if row else None
    finally:
        conn.close()


def get_all_patterns():
    conn = _connect()
    try:
        cursor = conn.cursor()
        cursor.execute("""
            SELECT day_of_week, hour, avg_best_price, sample_count
            FROM daily_patterns
            ORDER BY day_of_week, hour
        """)
        return [dict(r) for r in cursor.fetchall()]
    finally:
        conn.close()


import re


from config import ALLOWED_BANKS


def _get_bank_name(trade_methods):
    matched = []
    for m in trade_methods:
        raw = m.get("tradeMethodName", "").lower()
        if not raw:
            continue
        cleaned = re.sub(r"\(.*?\)", "", raw).replace(" ", "").replace("-", "")
        for bank in ALLOWED_BANKS:
            if bank.lower() in cleaned and bank not in matched:
                matched.append(bank)
    return "/".join(matched) if matched else "—"
