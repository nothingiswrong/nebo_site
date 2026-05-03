import json
import os
import tempfile
import time
from copy import deepcopy
from datetime import datetime, timezone
from urllib.parse import urlencode
from urllib.request import Request, urlopen

RATE_OUT_FILE = "/data/rate.json"
COURSE_PAGE_OUT_FILE = "/data/course-page.json"
MARGINS_FILE = "/data/margins.json"

_SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
MARGINS_DEFAULTS_FILE = os.path.join(_SCRIPT_DIR, "data", "margins.defaults.json")

INTERVAL = 30
TIMEOUT = 5
RETRIES = 3
RETRY_DELAY = 2

PAIR_RATES_TTL = 30
CHART_TTLS = {
    "1D": 60,
    "1W": 300,
    "1M": 900,
    "1Y": 3600,
}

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


def clamp_margin(value):
    return max(0.0, min(float(value), 0.999))


def load_margins_dict():
    raw_usdt_rub = 0.1
    raw_rub_usdt = 0.05
    if os.path.exists(MARGINS_FILE):
        with open(MARGINS_FILE, encoding="utf-8") as handle:
            user = json.load(handle)
        raw_usdt_rub = user.get("USDT_RUB", raw_usdt_rub)
        raw_rub_usdt = user.get("RUB_USDT", raw_rub_usdt)
    elif os.path.exists(MARGINS_DEFAULTS_FILE):
        with open(MARGINS_DEFAULTS_FILE, encoding="utf-8") as handle:
            defaults = json.load(handle)
        raw_usdt_rub = defaults.get("USDT_RUB", raw_usdt_rub)
        raw_rub_usdt = defaults.get("RUB_USDT", raw_rub_usdt)
    return {
        "USDT_RUB": clamp_margin(raw_usdt_rub),
        "RUB_USDT": clamp_margin(raw_rub_usdt),
    }


def compute_customer_rates(spot, margins):
    rate_sell_usdt = spot * (1 - margins["USDT_RUB"])
    rate_buy_usdt_rub = spot / (1 - margins["RUB_USDT"])
    return rate_sell_usdt, rate_buy_usdt_rub


def apply_margins_to_pair_rates(pair_rates, margins):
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


def build_rate_payload(spot, margins, ok=True, stale=False, error=None, source="coingecko"):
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


def spot_from_last_rate_payload(payload):
    if payload.get("spot") is not None:
        return float(payload["spot"])
    if payload.get("rate") is not None:
        return float(payload["rate"])
    return 0.0


def fetch_json(url):
    request = Request(url, headers={"User-Agent": "rate-updater"})
    with urlopen(request, timeout=TIMEOUT) as response:
        return json.loads(response.read().decode())


def fetch_rate():
    data = fetch_json(
        "https://api.coingecko.com/api/v3/simple/price?ids=tether&vs_currencies=rub"
    )
    return float(data["tether"]["rub"])


def fetch_pair_rates():
    data = fetch_json(
        "https://api.coingecko.com/api/v3/simple/price?ids=tether,bitcoin,ethereum&vs_currencies=usd,rub"
    )

    return {
        "USDT_RUB": {
            "label": PAIRS["USDT_RUB"]["label"],
            "value": float(data["tether"]["rub"]),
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


def build_market_chart_url(pair_config, range_config):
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


def fetch_chart(pair_key, range_key):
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


def atomic_write(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=os.path.dirname(path))

    try:
        with os.fdopen(fd, "w", encoding="utf-8") as file_handle:
            json.dump(data, file_handle, ensure_ascii=False)
            file_handle.flush()
            os.fsync(file_handle.fileno())

        os.chmod(tmp, 0o644)
        os.replace(tmp, path)
    finally:
        if os.path.exists(tmp):
            os.remove(tmp)


def safe_fetch(fetcher, *args):
    last_error = None

    for _ in range(RETRIES):
        try:
            return fetcher(*args)
        except Exception as error:
            last_error = error
            time.sleep(RETRY_DELAY)

    raise last_error


def ensure_course_page_state(state):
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


def should_refresh(last_updated_at, ttl_seconds, now_ts):
    if not last_updated_at:
        return True

    try:
        last_updated_ts = datetime.fromisoformat(last_updated_at).timestamp()
    except ValueError:
        return True

    return now_ts - last_updated_ts >= ttl_seconds


def bootstrap_margins_file():
    if os.path.exists(MARGINS_FILE):
        return
    raw_usdt_rub = 0.1
    raw_rub_usdt = 0.05
    if os.path.exists(MARGINS_DEFAULTS_FILE):
        with open(MARGINS_DEFAULTS_FILE, encoding="utf-8") as handle:
            defaults = json.load(handle)
        raw_usdt_rub = float(defaults.get("USDT_RUB", raw_usdt_rub))
        raw_rub_usdt = float(defaults.get("RUB_USDT", raw_rub_usdt))
    atomic_write(
        MARGINS_FILE,
        {
            "USDT_RUB": clamp_margin(raw_usdt_rub),
            "RUB_USDT": clamp_margin(raw_rub_usdt),
            "updated_at": None,
            "updated_by": "bootstrap",
        },
    )


def ensure_bootstrap_files():
    bootstrap_margins_file()

    if not os.path.exists(RATE_OUT_FILE):
        margins = load_margins_dict()
        atomic_write(
            RATE_OUT_FILE,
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

    if not os.path.exists(COURSE_PAGE_OUT_FILE):
        payload = ensure_course_page_state(None)
        payload["updated_at"] = None
        payload["source"] = "bootstrap"
        atomic_write(COURSE_PAGE_OUT_FILE, payload)


def update_course_page_payload(last_payload):
    payload = ensure_course_page_state(last_payload)
    now = datetime.now(timezone.utc).isoformat()
    now_ts = time.time()
    errors = []
    margins = load_margins_dict()

    if should_refresh(payload.get("pair_rates_updated_at"), PAIR_RATES_TTL, now_ts):
        try:
            payload["pair_rates"] = safe_fetch(fetch_pair_rates)
            payload["pair_rates_updated_at"] = now
        except Exception as error:
            errors.append(f"pair_rates: {error}")

    if payload.get("pair_rates"):
        payload["pair_rates"] = apply_margins_to_pair_rates(payload["pair_rates"], margins)

    for pair_key in PAIRS:
        for range_key, ttl_seconds in CHART_TTLS.items():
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


def loop():
    ensure_bootstrap_files()

    last_good_rate = None
    last_course_page_payload = None

    while True:
        start = time.time()
        margins = load_margins_dict()

        try:
            spot = safe_fetch(fetch_rate)
            rate_payload = build_rate_payload(spot, margins, ok=True, stale=False)
            last_good_rate = rate_payload
            atomic_write(RATE_OUT_FILE, rate_payload)
        except Exception as error:
            if last_good_rate:
                spot = spot_from_last_rate_payload(last_good_rate)
                if spot > 0:
                    failed_payload = build_rate_payload(
                        spot,
                        margins,
                        ok=False,
                        stale=True,
                        error=str(error),
                    )
                    atomic_write(RATE_OUT_FILE, failed_payload)

        try:
            course_page_payload = update_course_page_payload(last_course_page_payload)
            last_course_page_payload = course_page_payload
            atomic_write(COURSE_PAGE_OUT_FILE, course_page_payload)
        except Exception as error:
            if last_course_page_payload:
                failed_course_page_payload = ensure_course_page_state(dict(last_course_page_payload))
                margins = load_margins_dict()
                if failed_course_page_payload.get("pair_rates"):
                    failed_course_page_payload["pair_rates"] = apply_margins_to_pair_rates(
                        failed_course_page_payload["pair_rates"], margins
                    )
                failed_course_page_payload["updated_at"] = datetime.now(timezone.utc).isoformat()
                failed_course_page_payload["ok"] = False
                failed_course_page_payload["stale"] = True
                failed_course_page_payload["errors"] = [str(error)]
                atomic_write(COURSE_PAGE_OUT_FILE, failed_course_page_payload)

        elapsed = time.time() - start
        time.sleep(max(0, INTERVAL - elapsed))


if __name__ == "__main__":
    loop()
