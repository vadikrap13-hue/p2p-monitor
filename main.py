import asyncio
import logging
from datetime import datetime, timezone

from apscheduler.schedulers.asyncio import AsyncIOScheduler

from config import SCRAPE_INTERVAL_MINUTES, TELEGRAM_TOKEN
from p2p_client import fetch_ads
from filter import apply as filter_offers
from storage import init_db, save_snapshot
from stats import aggregate_hour
from bot import create_app

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)
logger = logging.getLogger(__name__)


async def fetch_and_save():
    try:
        logger.info("Fetching Binance P2P offers...")
        offers = fetch_ads()
        top = filter_offers(offers)
        if not top:
            logger.warning("No offers passed filters")
            return
        ts = datetime.now(timezone.utc).isoformat()
        save_snapshot(ts, top)
    except Exception as e:
        logger.error("Fetch cycle failed: %s", e, exc_info=True)


async def hourly_aggregate():
    try:
        aggregate_hour()
    except Exception as e:
        logger.error("Hourly aggregate failed: %s", e, exc_info=True)


async def main():
    init_db()

    scheduler = AsyncIOScheduler()

    # Збір даних кожні N хвилин
    # misfire_grace_time=300 — якщо сервер спав, запустить одразу після пробудження
    # якщо пропустив не більше 5 хвилин
    scheduler.add_job(
        fetch_and_save,
        "interval",
        minutes=SCRAPE_INTERVAL_MINUTES,
        id="fetch_p2p",
        misfire_grace_time=300,
        coalesce=True,
    )

    # Агрегація щогодини о :00
    # misfire_grace_time=3600 — якщо сервер спав до години, запустить одразу після старту
    # coalesce=True — якщо пропустив кілька годин, запускає один раз (не кілька)
    scheduler.add_job(
        hourly_aggregate,
        "cron",
        minute=0,
        id="hourly_stats",
        misfire_grace_time=3600,
        coalesce=True,
    )

    # Додатково: агрегація через 2 хвилини після старту
    # Щоб не чекати до наступної :00 після перезапуску
    scheduler.add_job(
        hourly_aggregate,
        "date",
        run_date=datetime.now(timezone.utc).replace(second=0, microsecond=0),
        id="startup_aggregate",
        misfire_grace_time=120,
    )

    scheduler.start()
    logger.info(
        "Scheduler started: fetch every %d min, hourly stats at :00",
        SCRAPE_INTERVAL_MINUTES,
    )

    # The collector is the part that cannot be recovered later: a minute not
    # polled is gone for good, while the Telegram interface can be restored at
    # any time. So a missing or broken token degrades the service to
    # collector-only instead of stopping it.
    #
    # This must never fall back to some other service's token. It did: the
    # default here was the WoW tracker's bot, so both processes polled
    # getUpdates for one bot and each stole half the other's updates.
    app = create_app() if TELEGRAM_TOKEN.strip() else None
    if app is None:
        logger.warning(
            "No P2P_BOT_TOKEN configured - running collector only, without the "
            "Telegram bot. Set P2P_BOT_TOKEN to a bot of this service's own "
            "and restart to enable it."
        )
        try:
            while True:
                await asyncio.sleep(3600)
        except (asyncio.CancelledError, KeyboardInterrupt):
            pass
        finally:
            logger.info("Shutting down...")
            scheduler.shutdown()
        return

    logger.info("Starting Telegram bot...")
    async with app:
        await app.start()
        await app.updater.start_polling()
        logger.info("Bot is running. Press Ctrl+C to stop.")

        try:
            while True:
                await asyncio.sleep(3600)
        except (asyncio.CancelledError, KeyboardInterrupt):
            pass
        finally:
            logger.info("Shutting down...")
            await app.updater.stop()
            await app.stop()
            scheduler.shutdown()


if __name__ == "__main__":
    asyncio.run(main())
