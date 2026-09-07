# P2P Market Monitor

[![tests](https://github.com/simclup-dev/p2p-monitor/actions/workflows/tests.yml/badge.svg)](https://github.com/simclup-dev/p2p-monitor/actions/workflows/tests.yml)

24/7 monitor for the Binance P2P USDT/UAH order book. It answers one question with data
instead of gut feeling: **"when is the best time to convert?"**

Running unattended as a systemd service on a small ARM VPS since 15 May 2026.

## Measured, not estimated

Read from the live database on 7 September 2026.

| | |
|---|---|
| Collection period | 2026-05-15 → 2026-09-07 (115 days) |
| Ad records stored | **301,683** |
| Database | 39 MB SQLite |
| Cadence | one poll every 5 minutes — 2,880 records/day, held steady with no gap days |
| Coverage | 693 distinct advertisers across 19 banks |

2,880 records a day is 288 polls × the top 10 offers (`TOP_N = 10`, ranks 1–10), every
day, without a missing day — which is the only reason hourly and weekday patterns can be
computed at all.

## What it does

- Polls the live Binance P2P order book every 5 minutes, around the clock
- Filters offers by bank, amount range, and merchant remarks (excludes jar/FOP-only ads
  via configurable patterns)
- Stores every snapshot in SQLite, one row per advertised offer
- Aggregates hourly and weekday patterns to surface the best conversion windows
- Sends a Telegram alert **only** when the current rate beats the recent pattern —
  signal, not noise
- Serves a live dashboard with rate history and best-hour statistics

## Post-mortem: hourly aggregation was silently dead for 104 days

Fixed on 2026-09-07 and kept here rather than quietly deleted, because how it failed
is more instructive than that it failed. The regression tests in `tests/` fail against
the pre-fix code and pass against the current one.

**Symptom.** `snapshots` was current to the minute, while `hourly_stats` had not gained a
row since `2026-05-26T01:00:00+03:00`. Everything downstream of it — best-hour statistics
and the weekday pattern — was frozen at that date while the dashboard presented it as
current. Nothing alerted, because nothing had failed in any way a monitor can see.

**Why it was invisible.** The scheduled job ran every hour and *succeeded*:

```
[INFO] apscheduler: Job "hourly_aggregate (…)" executed successfully
```

There is no exception, no non-zero exit, no alert. The one clue is a `WARNING` the job
emits before returning — `No data in last hour for …, using latest` — which reads as a
transient gap in a service that otherwise looks healthy, and which then does not, in fact,
use the latest: the fallback branch logs its intent and falls through to a guard that is
false, so nothing is written. Two defects, one line apart.

**Root cause.** `snapshots.ts` is a TEXT column holding UTC ISO timestamps
(`2026-09-07T07:00:50+00:00`). The aggregator builds its window boundary in Kyiv time and
passes the string straight into `WHERE ts >= ?`. SQLite compares TEXT lexicographically,
so an offset-bearing timestamp only compares correctly against another string with the
same offset. Same instant, two spellings, opposite answers:

```
string passed by the code (Kyiv): 2026-09-07T09:00:00+03:00  -> 0 rows
same instant in UTC form        : 2026-09-07T06:00:00+00:00  -> 130 rows
```

The window was therefore always empty, and the aggregation always wrote nothing.

**The fix.** Normalise at the storage boundary: `get_snapshots_since()` converts whatever
it is handed to the UTC spelling the column uses, so no caller has to remember. The
fallback branch now actually uses the latest snapshot it announces. `backfill_p2p.py`
rebuilt the derived tables from the raw snapshots, which were never affected —
`hourly_stats` went from 141 rows to **2,455**, covering 2026-05-16 to 2026-09-07, and
`daily_patterns` filled to the complete 7 x 24 grid.

**The general lesson.** A timezone-aware comparison that reaches the database as a string
comparison is not timezone-aware at all. Compare instants, not spellings, and normalise
where the data is stored rather than at each call site. And a job that reports success
while writing nothing is worse than one that crashes: monitoring cannot tell it apart from
a healthy one, which is why this took 104 days to notice.

## Tests

`python -m pytest` runs 12 tests on every push (Python 3.11-3.13). They build a throwaway
SQLite database with the real schema, use no network and no credentials, and pin the
window semantics the defect above turned on: the same instant written with any UTC offset
must select the same rows, a naive boundary is read as UTC, an empty window stays
reachable, and the hourly job must either write a row or write nothing for a stated
reason. Seven of the twelve fail against the pre-fix code.

## Architecture

```
APScheduler (async) ──> p2p_client (Binance P2P API)
        │                      │
        │                filter.py (banks, amounts, remark patterns)
        │                      │
        ├──> storage.py (SQLite: snapshots, hourly_stats, daily_patterns)
        ├──> stats.py   (hourly aggregation, pattern detection)
        └──> bot.py     (Telegram alerts + dashboard)
```

Single async process, no external services beyond Telegram.

## Setup

```bash
pip install -r requirements.txt
export P2P_BOT_TOKEN="your-telegram-bot-token"
export P2P_ALLOWED_USER_IDS="123456789"   # your Telegram user ID (ask @userinfobot)
python main.py
```

`P2P_ALLOWED_USER_IDS` locks the bot to specific Telegram accounts — without it, anyone
who discovers the bot can query it.

Tune `config.py` for your banks, amount range, and filter patterns. The defaults target
UAH offers from major Ukrainian banks.

## Limits worth knowing

- One exchange, one pair. Nothing here arbitrages across venues.
- The filter is pattern-based on free-text merchant remarks, so a reworded ad can slip
  through it.
- `backfill_p2p.py` rebuilds `hourly_stats` and `daily_patterns` from the raw snapshots at
  any time; it is idempotent (upserts, never deletes) and resolves the database next to
  itself rather than by an absolute path.

## Stack

Python · APScheduler · Binance P2P API · Telegram Bot API · SQLite
