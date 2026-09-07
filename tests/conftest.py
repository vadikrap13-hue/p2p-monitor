"""Test fixtures: a real SQLite database in a temp directory, never the live one."""
import sys
import zoneinfo
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))


@pytest.fixture
def db(tmp_path, monkeypatch):
    """storage bound to a throwaway database, with the real schema."""
    import storage

    monkeypatch.setattr(storage, "DB_DIR", str(tmp_path))
    monkeypatch.setattr(storage, "DB_PATH", str(tmp_path / "p2p_data.db"))
    storage.init_db()
    return storage


def offer(price, advertiser="acme", rank_bank="Mono"):
    return {
        "price": price,
        "advertiser": advertiser,
        "min_amount": 500.0,
        "max_amount": 50000.0,
        "trade_methods": [{"tradeMethodName": rank_bank}],
        "remark": "",
        "tags": "",
    }


@pytest.fixture
def utc_now():
    """The collector's own clock: main.py stores datetime.now(timezone.utc)."""
    return datetime.now(timezone.utc).replace(microsecond=0)


@pytest.fixture
def seeded(db, utc_now):
    """Snapshots at -90, -30 and -5 minutes, stored the way the collector stores them."""
    for minutes, price in ((90, 41.0), (30, 42.0), (5, 43.0)):
        ts = (utc_now - timedelta(minutes=minutes)).isoformat()
        db.save_snapshot(ts, [offer(price)])
    return db


@pytest.fixture
def hour_start_kyiv():
    """The boundary aggregate_hour() computes for itself.

    Anchoring the fixtures to it keeps the aggregation tests independent of what
    minute of the hour they happen to run at - seeding relative to "now" puts a
    row inside or outside the window depending on the wall clock, which is a
    test that fails at random rather than a test that fails on a defect.
    """
    return datetime.now(zoneinfo.ZoneInfo("Europe/Kyiv")).replace(
        minute=0, second=0, microsecond=0)


@pytest.fixture
def seeded_for_hour(db, hour_start_kyiv):
    """One row before the aggregation window, two inside it."""
    for delta, price in ((timedelta(hours=2), 41.0),
                         (timedelta(minutes=50), 42.0),
                         (timedelta(minutes=10), 43.0)):
        ts = (hour_start_kyiv - delta).astimezone(timezone.utc).isoformat()
        db.save_snapshot(ts, [offer(price)])
    return db
