from __future__ import annotations

import json
import os
import threading
import time
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from app.config import settings
from app.margins import apply_margins_to_pair_rates, load_margins_dict
from app.storage import atomic_write

_state_lock = threading.Lock()

PAIRS = {
    "USDT_RUB": {
        "label": "USDT/RUB",
        "coin_id": "tether",
        "vs_currency": "rub",
        "price_decimals": 4,
    },
    "BTC_USDT": {
        "label": "BTC/USDT",
        "coin_id": "bitcoin",
        "vs_currency": "usd",
        "price_decimals": 2,
    },
    "ETH_USDT": {
        "label": "ETH/USDT",
        "coin_id": "ethereum",
        "vs_currency": "usd",
        "price_decimals": 2,
    },
}

RANGES = {
    "1D": {"days": 1},
    "1W": {"days": 7},
    "1M": {"days": 30},
    "1Y": {"days": 365},
}


def chart_ttls() -> dict[str, int]:
    return {
        "1D": settings.chart_ttls_1d,
        "1W": settings.chart_ttls_1w,
        "1M": settings.chart_ttls_1m,
        "1Y": settings.chart_ttls_1y,
    }


def fetch_json(url: str) -> dict[str, Any]:
    request = Request(url, headers={"User-Agent": "nebo-rate-updater"})
    with urlopen(request, timeout=settings.http_timeout) as response:
        return json.loads(response.read().decode())


def safe_fetch(fetcher, *args):
    last_error = None
    for _ in range(settings.http_retries):
        try:
            return fetcher(*args)
        except Exception as error:
            last_error = error
            time.sleep(settings.http_retry_delay)
    raise last_error


def fetch_rate() -> float:
    data = fetch_json(
        "https://api.coingecko.com/api/v3/simple/price?ids=tether&vs_currencies=rub"
    )
    return float(data["tether"]["rub"])


def fetch_pair_rates() -> dict:
    data = fetch_json(
        "https://api.coingecko.com/api/v3/simple/price?ids=tether,bitcoin,ethereum&vs_currencies=usd,rub"
    )
    rub = float(data["tether"]["rub"])
    return {
        "USDT_RUB": {
            "label": PAIRS["USDT_RUB"]["label"],
            "spot_value": rub,
            "value": rub,
            "price_decimals": PAIRS["USDT_RUB"]["price_decimals"],
        },
        "BTC_USDT": {
            "label": PAIRS["BTC_USDT"]["label"],
            "value": float(data["bitcoin"]["usd"]),
            "price_decimals": PAIRS["BTC_USDT"]["price_decimals"],
        },
        "ETH_USDT": {
            "label": PAIRS["ETH_USDT"]["label"],
            "value": float(data["ethereum"]["usd"]),
            "price_decimals": PAIRS["ETH_USDT"]["price_decimals"],
        },
    }


def build_market_chart_url(pair_config: dict, range_config: dict) -> str:
    params = {
        "vs_currency": pair_config["vs_currency"],
        "days": str(range_config["days"]),
    }
    if range_config["days"] > 90:
        params["interval"] = "daily"
    return (
        f"https://api.coingecko.com/api/v3/coins/{pair_config['coin_id']}/market_chart?"
        f"{urlencode(params)}"
    )


def fetch_chart(pair_key: str, range_key: str) -> dict:
    pair_config = PAIRS[pair_key]
    range_config = RANGES[range_key]
    data = fetch_json(build_market_chart_url(pair_config, range_config))
    return {
        "pair": pair_key,
        "range": range_key,
        "label": pair_config["label"],
        "vs_currency": pair_config["vs_currency"],
        "days": range_config["days"],
        "prices": data.get("prices", []),
        "market_caps": data.get("market_caps", []),
        "total_volumes": data.get("total_volumes", []),
    }


def ensure_course_page_state(state: dict | None) -> dict:
    if state is None:
        return {
            "source": "coingecko",
            "pair_rates": {},
            "pair_rates_updated_at": None,
            "charts": {pair_key: {} for pair_key in PAIRS},
            "charts_updated_at": {pair_key: {} for pair_key in PAIRS},
            "ok": False,
            "stale": True,
        }

    state.setdefault("source", "coingecko")
    state.setdefault("pair_rates", {})
    state.setdefault("pair_rates_updated_at", None)
    state.setdefault("charts", {pair_key: {} for pair_key in PAIRS})
    state.setdefault("charts_updated_at", {pair_key: {} for pair_key in PAIRS})
    state.setdefault("ok", False)
    state.setdefault("stale", True)

    for pair_key in PAIRS:
        state["charts"].setdefault(pair_key, {})
        state["charts_updated_at"].setdefault(pair_key, {})

    return state


def should_refresh(last_updated_at: str | None, ttl_seconds: float, now_ts: float) -> bool:
    if not last_updated_at:
        return True
    try:
        last_updated_ts = datetime.fromisoformat(last_updated_at).timestamp()
    except ValueError:
        return True
    return now_ts - last_updated_ts >= ttl_seconds


def build_rate_payload(spot: float, margins: dict, ok=True, stale=False, error=None, source="coingecko"):
    from app.margins import compute_customer_rates

    rate_sell_usdt, rate_buy_usdt_rub = compute_customer_rates(spot, margins)
    payload = {
        "pair": "USDT_RUB",
        "spot": spot,
        "rate": rate_sell_usdt,
        "rate_sell_usdt": rate_sell_usdt,
        "rate_buy_usdt_rub": rate_buy_usdt_rub,
        "margins": dict(margins),
        "updated_at": datetime.now(timezone.utc).isoformat(),
        "ok": ok,
        "stale": stale,
        "source": source,
    }
    if error:
        payload["error"] = str(error)
    return payload


def spot_from_last_rate_payload(payload: dict) -> float:
    if payload.get("spot") is not None:
        return float(payload["spot"])
    if payload.get("rate") is not None:
        return float(payload["rate"])
    return 0.0


def update_course_page_payload(last_payload: dict | None) -> dict:
    payload = ensure_course_page_state(last_payload)
    now = datetime.now(timezone.utc).isoformat()
    now_ts = time.time()
    errors: list[str] = []
    margins = load_margins_dict()
    ttls = chart_ttls()

    if should_refresh(payload.get("pair_rates_updated_at"), settings.pair_rates_ttl, now_ts):
        try:
            payload["pair_rates"] = safe_fetch(fetch_pair_rates)
            payload["pair_rates_updated_at"] = now
        except Exception as error:
            errors.append(f"pair_rates: {error}")

    if payload.get("pair_rates"):
        payload["pair_rates"] = apply_margins_to_pair_rates(payload["pair_rates"], margins)

    for pair_key in PAIRS:
        for range_key, ttl_seconds in ttls.items():
            last_updated_at = payload["charts_updated_at"][pair_key].get(range_key)
            if not should_refresh(last_updated_at, ttl_seconds, now_ts):
                continue
            try:
                payload["charts"][pair_key][range_key] = safe_fetch(fetch_chart, pair_key, range_key)
                payload["charts_updated_at"][pair_key][range_key] = now
            except Exception as error:
                errors.append(f"{pair_key}/{range_key}: {error}")

    payload["updated_at"] = now
    payload["ok"] = not errors
    payload["stale"] = bool(errors)

    if errors:
        payload["errors"] = errors
    else:
        payload.pop("errors", None)

    return payload


def bootstrap_files() -> None:
    from app.margins import bootstrap_margins_file

    bootstrap_margins_file()

    rate_path = settings.rate_out_file
    course_path = settings.course_page_out_file

    if not os.path.exists(rate_path):
        margins = load_margins_dict()
        atomic_write(
            rate_path,
            {
                "pair": "USDT_RUB",
                "spot": 0,
                "rate": 0,
                "rate_sell_usdt": 0,
                "rate_buy_usdt_rub": 0,
                "margins": margins,
                "updated_at": None,
                "ok": False,
                "stale": True,
                "source": "bootstrap",
            },
        )

    if not os.path.exists(course_path):
        cpayload = ensure_course_page_state(None)
        cpayload["updated_at"] = None
        cpayload["source"] = "bootstrap"
        atomic_write(course_path, cpayload)


@dataclass
class RateUpdaterState:
    last_good_rate: dict | None = None
    last_course_page_payload: dict | None = None


def _spot_usdt_rub_from_pair_rates(payload: dict | None) -> float:
    if not payload:
        return 0.0
    entry = (payload.get("pair_rates") or {}).get("USDT_RUB") or {}
    try:
        raw = entry.get("spot_value")
        if raw is not None:
            s = float(raw)
            return s if s > 0 else 0.0
    except (TypeError, ValueError):
        pass
    return 0.0


def _resolve_spot_and_flags(state: RateUpdaterState) -> tuple[float, bool, bool]:
    """Текущий спот USDT/RUB и флаги ok/stale с последнего удачного rate payload."""
    if state.last_good_rate:
        try:
            spot = float(state.last_good_rate.get("spot") or 0)
            if spot > 0:
                return (
                    spot,
                    bool(state.last_good_rate.get("ok", True)),
                    bool(state.last_good_rate.get("stale", False)),
                )
        except (TypeError, ValueError):
            pass

    rate_path = settings.rate_out_file
    if os.path.exists(rate_path):
        try:
            with open(rate_path, encoding="utf-8") as handle:
                disk = json.load(handle)
            spot = float(disk.get("spot") or disk.get("rate") or 0)
            if spot > 0:
                return spot, bool(disk.get("ok", True)), bool(disk.get("stale", False))
        except Exception:
            pass

    lp = state.last_course_page_payload
    if isinstance(lp, dict):
        s = _spot_usdt_rub_from_pair_rates(lp)
        if s > 0:
            return s, bool(lp.get("ok", True)), bool(lp.get("stale", False))

    if os.path.exists(settings.course_page_out_file):
        try:
            with open(settings.course_page_out_file, encoding="utf-8") as handle:
                disk_cp = json.load(handle)
            s = _spot_usdt_rub_from_pair_rates(disk_cp)
            if s > 0:
                return s, bool(disk_cp.get("ok", True)), bool(disk_cp.get("stale", False))
        except Exception:
            pass

    return 0.0, True, False


def recompute_outputs_with_current_margins(state: RateUpdaterState) -> None:
    """После сохранения margins.json — сразу пересчитать клиентские курсы без CoinGecko."""
    with _state_lock:
        margins = load_margins_dict()
        spot, prev_ok, prev_stale = _resolve_spot_and_flags(state)

        if spot > 0:
            rate_payload = build_rate_payload(spot, margins, ok=prev_ok, stale=prev_stale)
            state.last_good_rate = rate_payload
            atomic_write(settings.rate_out_file, rate_payload)

        payload = state.last_course_page_payload
        if not payload and os.path.exists(settings.course_page_out_file):
            try:
                with open(settings.course_page_out_file, encoding="utf-8") as handle:
                    payload = json.load(handle)
            except Exception:
                payload = None

        if isinstance(payload, dict) and payload.get("pair_rates"):
            cp = ensure_course_page_state(dict(payload))
            cp["pair_rates"] = apply_margins_to_pair_rates(cp["pair_rates"], margins)
            cp["updated_at"] = datetime.now(timezone.utc).isoformat()
            state.last_course_page_payload = cp
            atomic_write(settings.course_page_out_file, cp)


def hydrate_state_from_disk(state: RateUpdaterState) -> None:
    """Подставляет последние JSON с диска — сохраняем TTL графиков между перезапусками и не дёргаем API впустую."""
    rate_path = settings.rate_out_file
    course_path = settings.course_page_out_file
    if os.path.exists(rate_path):
        try:
            with open(rate_path, encoding="utf-8") as handle:
                raw = json.load(handle)
            if isinstance(raw, dict):
                state.last_good_rate = raw
        except Exception:
            pass
    if os.path.exists(course_path):
        try:
            with open(course_path, encoding="utf-8") as handle:
                raw = json.load(handle)
            if isinstance(raw, dict):
                state.last_course_page_payload = raw
        except Exception:
            pass


def run_single_cycle(state: RateUpdaterState) -> None:
    with _state_lock:
        margins = load_margins_dict()

        try:
            spot = safe_fetch(fetch_rate)
            rate_payload = build_rate_payload(spot, margins, ok=True, stale=False)
            state.last_good_rate = rate_payload
            atomic_write(settings.rate_out_file, rate_payload)
        except Exception as error:
            if state.last_good_rate:
                spot = spot_from_last_rate_payload(state.last_good_rate)
                if spot > 0:
                    failed_payload = build_rate_payload(
                        spot,
                        margins,
                        ok=False,
                        stale=True,
                        error=str(error),
                    )
                    atomic_write(settings.rate_out_file, failed_payload)

        try:
            course_page_payload = update_course_page_payload(state.last_course_page_payload)
            state.last_course_page_payload = course_page_payload
            atomic_write(settings.course_page_out_file, course_page_payload)
        except Exception as error:
            if state.last_course_page_payload:
                failed_course_page_payload = ensure_course_page_state(dict(state.last_course_page_payload))
                margins = load_margins_dict()
                if failed_course_page_payload.get("pair_rates"):
                    failed_course_page_payload["pair_rates"] = apply_margins_to_pair_rates(
                        failed_course_page_payload["pair_rates"], margins
                    )
                failed_course_page_payload["updated_at"] = datetime.now(timezone.utc).isoformat()
                failed_course_page_payload["ok"] = False
                failed_course_page_payload["stale"] = True
                failed_course_page_payload["errors"] = [str(error)]
                atomic_write(settings.course_page_out_file, failed_course_page_payload)


def sync_loop_iteration(state: RateUpdaterState) -> None:
    start = time.time()
    run_single_cycle(state)
    elapsed = time.time() - start
    time.sleep(max(0, settings.update_interval_sec - elapsed))


def run_tick_blocking(state: RateUpdaterState) -> None:
    """Single iteration including pacing sleep (for asyncio.to_thread)."""
    sync_loop_iteration(state)
