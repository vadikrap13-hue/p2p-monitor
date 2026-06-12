import logging
from datetime import datetime

from telegram import Update
from telegram.ext import Application, CommandHandler, ContextTypes

from config import TELEGRAM_TOKEN, TOP_N, ALLOWED_USER_IDS
from storage import init_db
from stats import (
    get_best_now,
    get_top_now,
    get_best_last_hour,
    get_best_last_n_hours,
    get_today_summary,
    get_recommendation,
)

logger = logging.getLogger(__name__)

DAYS_UA = ["Понеділок", "Вівторок", "Середа", "Четвер", "П'ятниця", "Субота", "Неділя"]


def restricted(handler):
    """Reject commands from users outside ALLOWED_USER_IDS (if configured)."""
    async def wrapper(update: Update, context: ContextTypes.DEFAULT_TYPE):
        user = update.effective_user
        if ALLOWED_USER_IDS and (not user or user.id not in ALLOWED_USER_IDS):
            logger.warning("Rejected command from unauthorized user id=%s", user.id if user else "?")
            return
        return await handler(update, context)
    return wrapper


async def cmd_start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "👋 Привіт! Я бот моніторингу P2P курсів Binance (USDT/UAH).\n\n"
        "Команди:\n"
        "/best — найвигідніший курс зараз\n"
        "/top — топ-10 пропозицій\n"
        "/hour — найкращий курс за останню годину\n"
        "/today — статистика за сьогодні\n"
        "/stats N — статистика за N годин\n"
        "/recommend — рекомендація на основі історії\n\n"
        "Дані оновлюються кожні 5 хвилин."
    )


async def cmd_best(update: Update, context: ContextTypes.DEFAULT_TYPE):
    best = get_best_now()
    if not best:
        await update.message.reply_text("😴 Ще немає даних. Зачекай першого збору (5 хв).")
        return

    tags = _fmt_tags(best.get("tags", ""))
    await update.message.reply_text(
        f"💰 <b>Найвигідніший курс</b>\nПродаж USDT → UAH\n\n"
        f"🏆 <b>{best['price']:.2f} грн</b>\n"
        f"Продавець: {best['advertiser']}\n"
        f"Банк: {best['bank']}\n"
        f"Сума: {_fmt_amount(best)} грн\n"
        f"⏰ {_fmt_ts(best['ts'])}\n"
        f"{tags}",
        parse_mode="HTML",
    )


async def cmd_top(update: Update, context: ContextTypes.DEFAULT_TYPE):
    ts, offers = get_top_now()
    if not offers:
        await update.message.reply_text("😴 Ще немає даних. Зачекай першого збору (5 хв).")
        return

    lines = [f"📊 <b>Топ-{TOP_N} пропозицій</b>\n⏰ {_fmt_ts(ts)}\n"]
    for i, o in enumerate(offers, 1):
        tags = _fmt_tags(o.get("tags", ""))
        lines.append(
            f"{i}. <b>{o['price']:.2f}</b> — {o['advertiser']}\n"
            f"   🏦 {o['bank']} | {_fmt_amount(o)} грн{tags}"
        )

    await update.message.reply_text("\n".join(lines), parse_mode="HTML")


async def cmd_hour(update: Update, context: ContextTypes.DEFAULT_TYPE):
    data = get_best_last_hour()
    if not data:
        await update.message.reply_text("😴 Немає даних за останню годину.")
        return

    await update.message.reply_text(
        f"⏰ <b>Найкращий курс за останню годину</b>\n\n"
        f"🏆 <b>{data['best_price']:.2f} грн</b>\n"
        f"Продавець: {data['best_advertiser']}\n"
        f"Середній курс: {data['avg_price']:.2f} грн\n"
        f"Вибірка: {data['sample_count']} пропозицій\n"
        f"⏱ {_fmt_iso_hour(data['hour_start'])}",
        parse_mode="HTML",
    )


async def cmd_today(update: Update, context: ContextTypes.DEFAULT_TYPE):
    today = get_today_summary()
    if not today:
        await update.message.reply_text("😴 Ще немає даних за сьогодні.")
        return

    await update.message.reply_text(
        f"📅 <b>Статистика за сьогодні</b>\n\n"
        f"🏆 Найкращий курс: <b>{today['best_price']:.2f} грн</b>\n"
        f"Продавець: {today['best_advertiser']}\n"
        f"Година: {_fmt_iso_hour(today['best_hour'])}\n"
        f"Годин з даними: {today['total_hours']}",
        parse_mode="HTML",
    )


async def cmd_stats(update: Update, context: ContextTypes.DEFAULT_TYPE):
    args = context.args
    hours = 24
    if args:
        try:
            hours = max(1, int(args[0]))
        except ValueError:
            pass
    hours = min(hours, 720)

    best = get_best_last_n_hours(hours)
    if not best:
        await update.message.reply_text(f"😴 Немає даних за останні {hours} год.")
        return

    await update.message.reply_text(
        f"📈 <b>Статистика за {hours} год</b>\n\n"
        f"🏆 Найкращий курс: <b>{best['best_price']:.2f} грн</b>\n"
        f"Продавець: {best['best_advertiser']}\n"
        f"Середній: {best['avg_price']:.2f} грн\n"
        f"⏱ {_fmt_iso_hour(best['hour_start'])}",
        parse_mode="HTML",
    )


async def cmd_recommend(update: Update, context: ContextTypes.DEFAULT_TYPE):
    rec = get_recommendation()
    if not rec:
        await update.message.reply_text(
            "📊 Ще недостатньо даних для рекомендації.\n"
            "Зазвичай потрібно мінімум 3 спостереження в один і той самий час."
        )
        return

    await update.message.reply_text(
        f"📈 <b>Рекомендація на основі історії</b>\n\n"
        f"Найкращий курс зазвичай:\n"
        f"📅 {rec['day']}, {rec['hour_start']}:00-{rec['hour_end']}:00\n"
        f"💰 Середній курс: <b>{rec['price']:.2f} грн</b>\n"
        f"📊 На основі {rec['samples']} спостережень",
        parse_mode="HTML",
    )


def _fmt_tags(tags_str):
    if not tags_str:
        return "\n   ✅ Без частин"
    parts = [t.strip() for t in tags_str.split(",") if t.strip()]
    if "частини" in parts:
        return "\n   ⚠️ Можливі платежі частинами"
    return ""


def _fmt_amount(o):
    try:
        lo = int(o.get("min_amount", 0))
        hi = int(o.get("max_amount", 0))
        if lo and hi:
            return f"{lo:,}-{hi:,}"
        if lo:
            return f"від {lo:,}"
        if hi:
            return f"до {hi:,}"
    except (ValueError, TypeError):
        pass
    return "—"


def _fmt_ts(ts_str):
    try:
        dt = datetime.fromisoformat(ts_str)
        return dt.strftime("%d.%m.%Y %H:%M")
    except (ValueError, TypeError):
        return ts_str


def _fmt_iso_hour(hs):
    try:
        dt = datetime.fromisoformat(hs)
        return dt.strftime("%d.%m.%Y %H:00")
    except (ValueError, TypeError):
        return hs


def create_app():
    init_db()

    if not TELEGRAM_TOKEN or TELEGRAM_TOKEN.startswith("ЗАМІНИ"):
        logger.error(
            "❌ TELEGRAM_TOKEN не встановлено.\n"
            "1. Відкрий https://t.me/BotFather\n"
            "2. Надішли /newbot і створи бота\n"
            "3. Скопіюй токен\n"
            "4. Встанови: $env:P2P_BOT_TOKEN = \"твій_токен\"\n"
            "   Або впиши токен у файл config.py"
        )
        return None

    app = Application.builder().token(TELEGRAM_TOKEN).connect_timeout(30).read_timeout(30).write_timeout(30).build()

    app.add_handler(CommandHandler("start", restricted(cmd_start)))
    app.add_handler(CommandHandler("best", restricted(cmd_best)))
    app.add_handler(CommandHandler("top", restricted(cmd_top)))
    app.add_handler(CommandHandler("hour", restricted(cmd_hour)))
    app.add_handler(CommandHandler("today", restricted(cmd_today)))
    app.add_handler(CommandHandler("stats", restricted(cmd_stats)))
    app.add_handler(CommandHandler("recommend", restricted(cmd_recommend)))

    return app
