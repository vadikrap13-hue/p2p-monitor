import re
import logging
from config import (
    ALLOWED_BANKS,
    EXCLUDED_BANKS,
    BANKA_EXCLUDE_PATTERNS,
    FOP_EXCLUDE_PATTERNS,
    FOP_INCLUDE_PATTERNS,
    INSTALLMENT_TAG_PATTERNS,
    AMOUNT_MIN,
    AMOUNT_MAX,
    MIN_FINISH_RATE,
    MIN_ORDERS,
    TOP_N,
)

logger = logging.getLogger(__name__)


def apply(offers):
    filtered = []
    for offer in offers:
        if not _passes_bank_filter(offer):
            continue
        if _is_banka_excluded(offer):
            continue
        if _is_mono_only(offer):
            continue
        if not _passes_amount_filter(offer):
            continue
        if not _passes_seller_filter(offer):
            continue
        if _is_fop_excluded(offer):
            continue

        tags = _get_tags(offer)
        offer["tags"] = tags
        filtered.append(offer)

    filtered.sort(key=lambda o: o["price"], reverse=True)
    top = filtered[:TOP_N]

    logger.info(
        "Filter: %d raw → %d passed → top %d",
        len(offers), len(filtered), len(top)
    )
    return top


def _passes_bank_filter(offer):
    methods = offer["trade_methods"]
    for m in methods:
        raw = m.get("tradeMethodName", "").lower()
        cleaned = re.sub(r"\(.*?\)", "", raw).replace(" ", "").replace("-", "")
        for bank in ALLOWED_BANKS:
            if bank.lower() in cleaned:
                return True
    return False


def _has_excluded_bank(offer):
    methods = offer["trade_methods"]
    for m in methods:
        raw = m.get("tradeMethodName", "").lower()
        cleaned = re.sub(r"\(.*?\)", "", raw).replace(" ", "").replace("-", "")
        for bank in EXCLUDED_BANKS:
            if bank.lower() in cleaned:
                return True
    return False


def _is_mono_only(offer):
    pay_types = [m.get("payType", "").lower() for m in offer["trade_methods"]]
    return all("monobank" in pt for pt in pay_types)


def _is_banka_excluded(offer):
    patterns = [p.lower() for p in BANKA_EXCLUDE_PATTERNS]
    remark = offer["remark"].lower()
    for p in patterns:
        if p in remark:
            return True
    for m in offer["trade_methods"]:
        name = re.sub(r"\(.*?\)", "", (m.get("tradeMethodName", "") + m.get("identifier", "")).lower())
        for p in patterns:
            if p in name:
                return True
    return False


def _passes_amount_filter(offer):
    min_a = offer["min_amount"]
    max_a = offer["max_amount"]
    if min_a == 0 and max_a == 0:
        return False
    if max_a > 0 and max_a < AMOUNT_MIN:
        return False
    if min_a > AMOUNT_MAX:
        return False
    return True


def _passes_seller_filter(offer):
    rate = offer["finish_rate"]
    orders = offer["order_count"]
    return rate >= MIN_FINISH_RATE and orders >= MIN_ORDERS


def _is_fop_excluded(offer):
    remark = offer["remark"].lower()
    has_exclusion = any(p.lower() in remark for p in FOP_EXCLUDE_PATTERNS)
    has_inclusion = any(p.lower() in remark for p in FOP_INCLUDE_PATTERNS)
    return has_exclusion and not has_inclusion


def _get_tags(offer):
    remark = offer["remark"].lower()
    tags = []
    for p in INSTALLMENT_TAG_PATTERNS:
        if p in remark:
            tags.append("частини")
            break
    return ",".join(tags)
