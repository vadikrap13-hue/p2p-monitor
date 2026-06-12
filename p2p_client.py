import requests
import logging
from config import FETCH_ROWS, FETCH_PAGES

logger = logging.getLogger(__name__)

BINANCE_P2P_URL = "https://p2p.binance.com/bapi/c2c/v2/friendly/c2c/adv/search"

HEADERS = {
    "Content-Type": "application/json",
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/120.0.0.0 Safari/537.36"
    ),
}


def fetch_ads(trade_type="SELL", asset="USDT", fiat="UAH", rows=FETCH_ROWS, pages=FETCH_PAGES):
    seen = set()
    all_offers = []

    for page in range(1, pages + 1):
        payload = {
            "asset": asset,
            "fiat": fiat,
            "tradeType": trade_type,
            "page": page,
            "rows": rows,
            "payTypes": [],
            "publisherType": None,
        }

        resp = requests.post(
            BINANCE_P2P_URL, headers=HEADERS, json=payload, timeout=15
        )
        resp.raise_for_status()
        data = resp.json()

        if data.get("code") != "000000":
            raise RuntimeError(f"Binance API error: {data.get('message', 'unknown')}")

        for item in data.get("data", []):
            adv = item.get("adv", {})
            advertiser = item.get("advertiser", {})
            adv_no = adv.get("advNo", "")

            if adv_no in seen:
                continue
            seen.add(adv_no)

            try:
                price = float(adv.get("price", 0))
            except (ValueError, TypeError):
                continue

            offer = {
                "adv_no": adv_no,
                "price": price,
                "advertiser": advertiser.get("nickName", "unknown"),
                "trade_methods": adv.get("tradeMethods", []),
                "min_amount": _parse_float(adv.get("minSingleTransAmount")),
                "max_amount": _parse_float(adv.get("maxSingleTransAmount")),
                "remark": adv.get("remark", "") or "",
                "finish_rate": _parse_float(advertiser.get("monthFinishRate")),
                "order_count": _parse_int(advertiser.get("monthOrderCount")),
                "user_type": advertiser.get("userType", "user"),
            }
            all_offers.append(offer)

    return all_offers


def _parse_float(val):
    if val is None:
        return 0.0
    try:
        return float(val)
    except (ValueError, TypeError):
        return 0.0


def _parse_int(val):
    if val is None:
        return 0
    try:
        return int(float(val))
    except (ValueError, TypeError):
        return 0
