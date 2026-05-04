import os
from pathlib import Path

_INFRA_ROOT = Path(__file__).resolve().parent.parent
_DEFAULT_MARGINS_DEFAULTS = _INFRA_ROOT / "data" / "margins.defaults.json"


class Settings:
    rate_out_file: str = os.environ.get("RATE_OUT_FILE", "/data/rate.json")
    course_page_out_file: str = os.environ.get("COURSE_PAGE_OUT_FILE", "/data/course-page.json")
    margins_path: str = os.environ.get("MARGINS_PATH", "/data/margins.json")
    margins_defaults_file: str = os.environ.get(
        "MARGINS_DEFAULTS_FILE",
        str(_DEFAULT_MARGINS_DEFAULTS),
    )

    update_interval_sec: int = int(os.environ.get("UPDATE_INTERVAL_SEC", "30"))
    http_timeout: int = int(os.environ.get("HTTP_TIMEOUT", "5"))
    http_retries: int = int(os.environ.get("HTTP_RETRIES", "3"))
    http_retry_delay: float = float(os.environ.get("HTTP_RETRY_DELAY", "2"))

    # 0 = каждый цикл тянуть pair_rates с CoinGecko (совпадает с cadence rate.json)
    pair_rates_ttl: int = int(os.environ.get("PAIR_RATES_TTL", "0"))
    chart_ttls_1d: int = int(os.environ.get("CHART_TTL_1D", "60"))
    chart_ttls_1w: int = int(os.environ.get("CHART_TTL_1W", "300"))
    chart_ttls_1m: int = int(os.environ.get("CHART_TTL_1M", "900"))
    chart_ttls_1y: int = int(os.environ.get("CHART_TTL_1Y", "3600"))

    admin_username: str = os.environ.get("ADMIN_USERNAME", "admin")
    admin_password: str = os.environ.get("ADMIN_PASSWORD", "admin")
    session_secret_key: str = os.environ.get("SESSION_SECRET_KEY", "dev-insecure-change-me")

    session_cookie_name: str = os.environ.get("SESSION_COOKIE_NAME", "nebo_session")
    session_https_only: bool = os.environ.get("SESSION_HTTPS_ONLY", "").lower() in ("1", "true", "yes")


settings = Settings()
