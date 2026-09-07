import logging
from datetime import datetime, timedelta, timezone
import zoneinfo
from storage import (
    get_latest_snapshot,
    get_snapshots_since,
    get_hourly_stats_last_n,
    get_hourly_stats_since,
    get_best_pattern,
    get_all_patterns,
    update_hourly_stats,
    update_daily_pattern,
)
from config import TOP_N, TIMEZONE

logger = logging.getLogger(__name__)

KYIV_TZ = zoneinfo.ZoneInfo(TIMEZONE)


def aggregate_hour():
    now = datetime.now(KYIV_TZ)
    hour_start = now.replace(minute=0, second=0, microsecond=0)
    one_hour_ago = (hour_start - timedelta(hours=1)).isoformat()
    hour_start_iso = hour_start.isoformat()

    rows = get_snapshots_since(one_hour_ago)
    if not rows:
        # Keep the promise this branch has always logged. Before, it announced
        # the fallback and then fell through to `if rows:` - which is false
        # here - so the hour was skipped in silence and left a permanent hole
        # in the series.
        ts, offers = get_latest_snapshot()
        if offers:
            logger.warning("No data in last hour for %s, using latest snapshot %s",
                           hour_start_iso, ts)
            rows = offers
        else:
            logger.warning("No data to aggregate for %s", hour_start_iso)
            return

    if rows:
        best = max(rows, key=lambda r: r["price"])
        total = sum(r["price"] for r in rows)
        count = len(rows)
        avg_price = round(total / count, 2)

        update_hourly_stats(hour_start_iso, best["price"], best["advertiser"], avg_price, count)

        day_of_week = hour_start.weekday()
        h = hour_start.hour
        update_daily_pattern(day_of_week, h, best["price"])

        logger.info(
            "Hourly %s: best=%.2f (%s), avg=%.2f, samples=%d",
            hour_start_iso, best["price"], best["advertiser"], avg_price, count,
        )


def get_best_now():
    ts, offers = get_latest_snapshot()
    if not offers:
        return None
    best = offers[0]
    best["ts"] = ts
    return best


def get_top_now():
    ts, offers = get_latest_snapshot()
    return ts, offers


def get_best_last_hour():
    rows = get_hourly_stats_last_n(1)
    return rows[0] if rows else None


def get_best_last_n_hours(n):
    rows = get_hourly_stats_last_n(n)
    if not rows:
        return None
    best = max(rows, key=lambda r: r["best_price"])
    return best


def get_stats_since(hours_ago):
    since = (datetime.now(KYIV_TZ) - timedelta(hours=hours_ago)).isoformat()
    return get_hourly_stats_since(since)


def get_recommendation():
    pattern = get_best_pattern(min_samples=3)
    if not pattern:
        return None
    days_ua = ["Понеділок", "Вівторок", "Середа", "Четвер", "П'ятниця", "Субота", "Неділя"]
    day_name = days_ua[pattern["day_of_week"]]
    h = pattern["hour"]
    return {
        "day": day_name,
        "hour_start": h,
        "hour_end": (h + 1) % 24,
        "price": round(pattern["avg_best_price"], 2),
        "samples": pattern["sample_count"],
    }


def get_today_summary():
    today_start = datetime.now(KYIV_TZ).replace(hour=0, minute=0, second=0, microsecond=0)
    stats = get_hourly_stats_since(today_start.isoformat())
    if not stats:
        return None
    best = max(stats, key=lambda r: r["best_price"])
    return {
        "best_price": best["best_price"],
        "best_advertiser": best["best_advertiser"],
        "best_hour": best["hour_start"],
        "total_hours": len(stats),
    }
