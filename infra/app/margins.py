import json
import os
from copy import deepcopy
from datetime import datetime, timezone

from app.config import settings
from app.storage import atomic_write


def clamp_margin(value: float) -> float:
    return max(0.0, min(float(value), 0.999))


def percent_to_fraction(percent: float) -> float:
    return max(0.0, min(float(percent) / 100.0, 0.999))


def load_margins_dict() -> dict:
    raw_usdt_rub = 0.1
    raw_rub_usdt = 0.05
    path = settings.margins_path
    defaults_path = settings.margins_defaults_file

    if os.path.exists(path):
        with open(path, encoding="utf-8") as handle:
            user = json.load(handle)
        raw_usdt_rub = user.get("USDT_RUB", raw_usdt_rub)
        raw_rub_usdt = user.get("RUB_USDT", raw_rub_usdt)
    elif os.path.exists(defaults_path):
        with open(defaults_path, encoding="utf-8") as handle:
            defaults = json.load(handle)
        raw_usdt_rub = defaults.get("USDT_RUB", raw_usdt_rub)
        raw_rub_usdt = defaults.get("RUB_USDT", raw_rub_usdt)

    return {
        "USDT_RUB": clamp_margin(raw_usdt_rub),
        "RUB_USDT": clamp_margin(raw_rub_usdt),
    }


def compute_customer_rates(spot: float, margins: dict) -> tuple[float, float]:
    rate_sell_usdt = spot * (1 - margins["USDT_RUB"])
    rate_buy_usdt_rub = spot / (1 - margins["RUB_USDT"])
    return rate_sell_usdt, rate_buy_usdt_rub


def apply_margins_to_pair_rates(pair_rates: dict | None, margins: dict) -> dict | None:
    if not pair_rates or "USDT_RUB" not in pair_rates:
        return pair_rates
    out = deepcopy(pair_rates)
    entry = out["USDT_RUB"]
    spot = float(entry.get("spot_value", entry["value"]))
    rate_sell_usdt, rate_buy_usdt_rub = compute_customer_rates(spot, margins)
    entry["spot_value"] = spot
    entry["value"] = rate_sell_usdt
    entry["rate_buy_usdt_rub"] = rate_buy_usdt_rub
    return out


def bootstrap_margins_file() -> None:
    if os.path.exists(settings.margins_path):
        return
    raw_usdt_rub = 0.1
    raw_rub_usdt = 0.05
    if os.path.exists(settings.margins_defaults_file):
        with open(settings.margins_defaults_file, encoding="utf-8") as handle:
            defaults = json.load(handle)
        raw_usdt_rub = float(defaults.get("USDT_RUB", raw_usdt_rub))
        raw_rub_usdt = float(defaults.get("RUB_USDT", raw_rub_usdt))

    atomic_write(
        settings.margins_path,
        {
            "USDT_RUB": clamp_margin(raw_usdt_rub),
            "RUB_USDT": clamp_margin(raw_rub_usdt),
            "updated_at": None,
            "updated_by": "bootstrap",
        },
    )


def read_margins_percent_response() -> dict:
    if not os.path.exists(settings.margins_path):
        return {
            "USDT_RUB": 10.0,
            "RUB_USDT": 5.0,
            "updated_at": None,
            "updated_by": None,
        }
    with open(settings.margins_path, encoding="utf-8") as handle:
        raw = json.load(handle)
    return {
        "USDT_RUB": float(raw.get("USDT_RUB", 0.1)) * 100,
        "RUB_USDT": float(raw.get("RUB_USDT", 0.05)) * 100,
        "updated_at": raw.get("updated_at"),
        "updated_by": raw.get("updated_by"),
    }


def save_margins_percent(usdt_rub_pct: float, rub_usdt_pct: float) -> None:
    data = {
        "USDT_RUB": percent_to_fraction(usdt_rub_pct),
        "RUB_USDT": percent_to_fraction(rub_usdt_pct),
        "updated_at": datetime.now(timezone.utc).isoformat(),
        "updated_by": "admin",
    }
    atomic_write(settings.margins_path, data)
