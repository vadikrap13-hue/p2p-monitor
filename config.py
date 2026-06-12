import os

TELEGRAM_TOKEN = os.environ.get("P2P_BOT_TOKEN", "")

# Comma-separated Telegram user IDs allowed to use the bot.
# Empty = open to anyone who finds the bot (not recommended).
# Find your ID by messaging @userinfobot.
ALLOWED_USER_IDS = [
    int(x) for x in os.environ.get("P2P_ALLOWED_USER_IDS", "").split(",") if x.strip()
]

ALLOWED_BANKS = [
    "MonoBank",
    "PUMB",
    "Sense",
]
# Note: these are substrings matched against trade method names.
# MonoBank matches "monobank" in "Monobank (Card)" / "Monobank (IBAN)"
# PUMB matches "pumb" in "PUMB (Card)" / "PUMB (IBAN)"
# Sense matches "sense" in "Sense SuperApp (Card)"

EXCLUDED_BANKS = []


BANKA_EXCLUDE_PATTERNS = ["банка", "на банку", "скарбничка", "jar"]

FOP_EXCLUDE_PATTERNS = [
    "тільки фоп", "тiльки фоп",
    "лише фоп", "лише фоп",
    "тільки на фоп", "тiльки на фоп",
    "лише на фоп",
    "вивожу тільки на фоп", "вивожу тiльки на фоп",
    "тільки тов", "тiльки тов",
    "лише тов",
    "тільки на тов", "тiльки на тов",
    "лише на тов",
    "вивожу тільки на тов", "вивожу тiльки на тов",
]

FOP_INCLUDE_PATTERNS = ["фіз", "физ", "фiз", "всі", "будь-як", "без обмеж", "юр", "підприєм", "люб"]

INSTALLMENT_TAG_PATTERNS = [
    "частин", "платеж", "дрібн", "шматк",
]

AMOUNT_MIN = 40000  # моя мінімальна сума виводу
AMOUNT_MAX = 60000  # моя максимальна сума виводу
MIN_FINISH_RATE = 0.85
MIN_ORDERS = 50
TOP_N = 10
SCRAPE_INTERVAL_MINUTES = 5
FETCH_ROWS = 20
FETCH_PAGES = 5

TIMEZONE = "Europe/Kyiv"
