# P2P Market Monitor

24/7 monitor for the Binance P2P USDT/UAH order book. It answers one question with data instead of gut feeling: **"when is the best time to convert?"**

![Dashboard](docs/screenshot.png)

## What it does

- Polls the live Binance P2P order book every few minutes, around the clock
- Filters offers by bank, amount range, and merchant remarks (excludes jar/FOP-only ads via configurable patterns)
- Stores every snapshot in SQLite — **59,000+ ad records** collected so far
- Aggregates hourly and daily patterns to surface the statistically best conversion windows
- Sends a Telegram alert **only** when the current rate beats the recent pattern — signal, not noise
- Serves a live dashboard with rate history and best-hour statistics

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

Single async process, no external services beyond Telegram. Runs unattended as a systemd service.

## Setup

```bash
pip install -r requirements.txt
export P2P_BOT_TOKEN="your-telegram-bot-token"
export P2P_ALLOWED_USER_IDS="123456789"   # your Telegram user ID (ask @userinfobot)
python main.py
```

`P2P_ALLOWED_USER_IDS` locks the bot to specific Telegram accounts — without it,
anyone who discovers the bot can query it.

Tune `config.py` for your banks, amount range, and filter patterns. The defaults target UAH offers from major Ukrainian banks.

## Stack

Python · APScheduler · Binance P2P API · Telegram Bot API · SQLite
