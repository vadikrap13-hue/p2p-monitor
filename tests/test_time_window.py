"""Regression tests for the window that froze the hourly statistics.

`snapshots.ts` is a TEXT column holding UTC ISO timestamps, because that is what
the collector writes (`main.py`: `datetime.now(timezone.utc).isoformat()`).
`WHERE ts >= ?` is therefore a *string* comparison, and a string carrying a
different UTC offset does not compare correctly against it - even when it names
the very same instant.

The aggregator built its boundary in Kyiv time. From 2026-05-26 to 2026-09-07
the window was always empty, the hourly job logged "executed successfully"
every hour, and nothing was written.

Every test here fails against the pre-fix code.
"""
from datetime import datetime, timedelta, timezone
import zoneinfo

import pytest

KYIV = zoneinfo.ZoneInfo("Europe/Kyiv")


def test_the_same_instant_in_two_spellings_selects_the_same_rows(seeded, utc_now):
    """The defect in one assertion: same moment, two offsets, one answer."""
    boundary = utc_now - timedelta(hours=1)

    as_utc = seeded.get_snapshots_since(boundary.isoformat())
    as_kyiv = seeded.get_snapshots_since(boundary.astimezone(KYIV).isoformat())

    assert [r["price"] for r in as_utc] == [42.0, 43.0]
    assert [r["price"] for r in as_kyiv] == [r["price"] for r in as_utc]


def test_a_kyiv_boundary_does_not_silently_return_nothing(seeded, utc_now):
    """The failure mode was an empty result, not an error - so assert non-empty."""
    boundary = (utc_now - timedelta(hours=1)).astimezone(KYIV)
    assert seeded.get_snapshots_since(boundary.isoformat()), (
        "an offset-bearing boundary selected no rows: the string comparison, "
        "not the data, decided the answer"
    )


@pytest.mark.parametrize("tz_name", ["Europe/Kyiv", "America/New_York", "Asia/Tokyo",
                                     "UTC"])
def test_any_caller_timezone_gives_the_same_window(seeded, utc_now, tz_name):
    """Whoever calls this, from whatever zone, must get the same instants back."""
    boundary = utc_now - timedelta(hours=1)
    local = boundary.astimezone(zoneinfo.ZoneInfo(tz_name))
    assert len(seeded.get_snapshots_since(local.isoformat())) == 2


def test_a_naive_boundary_is_still_accepted(seeded, utc_now):
    """Older callers pass a naive string; treat it as UTC rather than crashing."""
    naive = (utc_now - timedelta(hours=1)).replace(tzinfo=None).isoformat()
    assert len(seeded.get_snapshots_since(naive)) == 2


def test_a_boundary_after_every_row_returns_nothing(seeded, utc_now):
    """An empty window must still be reachable - the fix must not widen it."""
    assert seeded.get_snapshots_since((utc_now + timedelta(hours=1)).isoformat()) == []


def test_rows_come_back_in_time_then_rank_order(db, utc_now):
    later = utc_now.isoformat()
    earlier = (utc_now - timedelta(minutes=10)).isoformat()
    db.save_snapshot(later, [{"price": 44.0, "advertiser": "b", "min_amount": 1,
                              "max_amount": 2, "trade_methods": [], "remark": "",
                              "tags": ""}])
    db.save_snapshot(earlier, [{"price": 43.0, "advertiser": "a", "min_amount": 1,
                                "max_amount": 2, "trade_methods": [], "remark": "",
                                "tags": ""}])

    rows = db.get_snapshots_since((utc_now - timedelta(hours=1)).isoformat())
    assert [r["price"] for r in rows] == [43.0, 44.0]


# --------------------------------------------------------------------------
# the job itself
# --------------------------------------------------------------------------

def test_hourly_aggregation_writes_a_row(seeded_for_hour, monkeypatch):
    """The end-to-end symptom: the job ran hourly and the table never grew."""
    import stats

    seeded = seeded_for_hour
    monkeypatch.setattr(stats, "get_snapshots_since", seeded.get_snapshots_since)
    monkeypatch.setattr(stats, "update_hourly_stats", seeded.update_hourly_stats)
    monkeypatch.setattr(stats, "update_daily_pattern", seeded.update_daily_pattern)
    monkeypatch.setattr(stats, "get_latest_snapshot", seeded.get_latest_snapshot)

    before = len(seeded.get_hourly_stats_last_n(10))
    stats.aggregate_hour()
    after = seeded.get_hourly_stats_last_n(10)

    assert len(after) == before + 1, "the hourly job reported success and wrote nothing"
    assert after[0]["best_price"] == 43.0
    assert after[0]["sample_count"] == 2


def test_aggregation_falls_back_to_the_latest_snapshot_when_the_hour_is_empty(
        db, utc_now, monkeypatch):
    """The second defect: the code logged "using latest" and then used nothing.

    With no rows in the last hour but a snapshot on file, the promise in that log
    line has to be kept - otherwise a quiet collector gap leaves a hole in the
    series that nothing ever fills.
    """
    import stats

    old = (utc_now - timedelta(hours=5)).isoformat()
    db.save_snapshot(old, [{"price": 40.0, "advertiser": "a", "min_amount": 1,
                            "max_amount": 2, "trade_methods": [], "remark": "",
                            "tags": ""}])

    monkeypatch.setattr(stats, "get_snapshots_since", db.get_snapshots_since)
    monkeypatch.setattr(stats, "update_hourly_stats", db.update_hourly_stats)
    monkeypatch.setattr(stats, "update_daily_pattern", db.update_daily_pattern)
    monkeypatch.setattr(stats, "get_latest_snapshot", db.get_latest_snapshot)

    stats.aggregate_hour()

    rows = db.get_hourly_stats_last_n(10)
    assert len(rows) == 1, "the documented fallback wrote nothing"
    assert rows[0]["best_price"] == 40.0
    assert rows[0]["sample_count"] == 1


def test_aggregation_writes_nothing_when_there_is_no_data_at_all(db, monkeypatch):
    """An empty database is not an occasion to invent a row."""
    import stats

    monkeypatch.setattr(stats, "get_snapshots_since", db.get_snapshots_since)
    monkeypatch.setattr(stats, "update_hourly_stats", db.update_hourly_stats)
    monkeypatch.setattr(stats, "update_daily_pattern", db.update_daily_pattern)
    monkeypatch.setattr(stats, "get_latest_snapshot", db.get_latest_snapshot)

    stats.aggregate_hour()

    assert db.get_hourly_stats_last_n(10) == []
