#!/usr/bin/env python3
"""
Ретроспективне заповнення hourly_stats і daily_patterns
з наявних снепшотів у базі даних.
Запускати один раз.
"""

import sqlite3
import os
from datetime import datetime, timedelta
import zoneinfo

# Resolve next to this file, the way storage.py does. A hard-coded absolute
# path survives a host migration by pointing at a machine that no longer
# holds the database - and this script then reports "not found" and exits 0,
# so the recovery tool looks like it ran.
DB_PATH = os.environ.get(
    "P2P_DB_PATH",
    os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", "p2p_data.db"),
)
KYIV_TZ = zoneinfo.ZoneInfo("Europe/Kyiv")


def connect():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def get_all_snapshots(conn):
    cur = conn.execute("SELECT ts, rank, price, advertiser FROM snapshots ORDER BY ts ASC")
    return [dict(r) for r in cur.fetchall()]


def parse_ts(ts_str):
    """Парсить ISO timestamp і конвертує в Київський час."""
    dt = datetime.fromisoformat(ts_str)
    return dt.astimezone(KYIV_TZ)


def floor_hour(dt):
    """Округлює datetime до початку години."""
    return dt.replace(minute=0, second=0, microsecond=0)


def backfill(conn, snapshots):
    # Групуємо снепшоти по годинах (Київський час)
    hours = {}
    for row in snapshots:
        dt = parse_ts(row["ts"])
        hour_key = floor_hour(dt)
        if hour_key not in hours:
            hours[hour_key] = []
        hours[hour_key].append(row)

    print(f"Знайдено годин з даними: {len(hours)}")

    hourly_rows = []
    pattern_updates = {}  # (day_of_week, hour) -> list of best_prices

    for hour_dt, rows in sorted(hours.items()):
        # Тільки rank=1 — найкраща пропозиція кожного снепшоту
        # (або взагалі всі якщо rank не фільтрується)
        best_row = max(rows, key=lambda r: r["price"])
        prices = [r["price"] for r in rows]
        avg_price = round(sum(prices) / len(prices), 2)
        best_price = best_row["price"]
        best_adv = best_row["advertiser"]
        sample_count = len(rows)

        hour_iso = hour_dt.isoformat()
        hourly_rows.append((hour_iso, best_price, best_adv, avg_price, sample_count))

        # daily_patterns
        key = (hour_dt.weekday(), hour_dt.hour)
        if key not in pattern_updates:
            pattern_updates[key] = []
        pattern_updates[key].append(best_price)

    # Записуємо hourly_stats
    conn.executemany("""
        INSERT INTO hourly_stats (hour_start, best_price, best_advertiser, avg_price, sample_count)
        VALUES (?, ?, ?, ?, ?)
        ON CONFLICT(hour_start) DO UPDATE SET
            best_price = excluded.best_price,
            best_advertiser = excluded.best_advertiser,
            avg_price = excluded.avg_price,
            sample_count = excluded.sample_count
    """, hourly_rows)

    # Записуємо daily_patterns
    for (day_of_week, hour), prices in pattern_updates.items():
        avg = round(sum(prices) / len(prices), 2)
        samples = len(prices)
        conn.execute("""
            INSERT INTO daily_patterns (day_of_week, hour, avg_best_price, sample_count)
            VALUES (?, ?, ?, ?)
            ON CONFLICT(day_of_week, hour) DO UPDATE SET
                avg_best_price = excluded.avg_best_price,
                sample_count = excluded.sample_count
        """, (day_of_week, hour, avg, samples))

    conn.commit()

    print(f"Записано рядків hourly_stats: {len(hourly_rows)}")
    print(f"Записано рядків daily_patterns: {len(pattern_updates)}")

    # Виводимо топ-10 найкращих годин
    print("\n📊 Топ-10 найкращих годин (день тижня + година):")
    days_ua = ["Пн", "Вт", "Ср", "Чт", "Пт", "Сб", "Нд"]
    sorted_patterns = sorted(pattern_updates.items(),
                              key=lambda x: sum(x[1])/len(x[1]), reverse=True)
    for (dow, h), prices in sorted_patterns[:10]:
        avg = sum(prices) / len(prices)
        print(f"  {days_ua[dow]} {h:02d}:00  avg={avg:.2f}  samples={len(prices)}")

    # Топ годин незалежно від дня
    print("\n⏰ Найкращі години доби (незалежно від дня):")
    hour_agg = {}
    for (dow, h), prices in pattern_updates.items():
        if h not in hour_agg:
            hour_agg[h] = []
        hour_agg[h].extend(prices)
    for h, prices in sorted(hour_agg.items(), key=lambda x: sum(x[1])/len(x[1]), reverse=True)[:8]:
        avg = sum(prices) / len(prices)
        print(f"  {h:02d}:00  avg={avg:.2f}  samples={len(prices)}")


def main():
    if not os.path.exists(DB_PATH):
        # Exit non-zero: a recovery tool that cannot find the database has
        # failed, and must not be mistaken for one that had nothing to do.
        print(f"❌ База не знайдена: {DB_PATH}")
        raise SystemExit(1)

    conn = connect()
    snapshots = get_all_snapshots(conn)
    print(f"Завантажено снепшотів: {len(snapshots)}")

    if not snapshots:
        print("❌ Снепшотів немає")
        return

    first_ts = parse_ts(snapshots[0]["ts"])
    last_ts = parse_ts(snapshots[-1]["ts"])
    print(f"Діапазон: {first_ts.strftime('%d.%m.%Y %H:%M')} — {last_ts.strftime('%d.%m.%Y %H:%M')}")

    backfill(conn, snapshots)
    conn.close()
    print("\n✅ Готово!")


if __name__ == "__main__":
    main()
