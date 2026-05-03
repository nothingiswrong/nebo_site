# Rate Updater Setup

This folder contains minimal infra to keep `USDT/RUB` rate updated server-side and to prepare chart data for the exchange rates page.

## Files

- `infra/nginx/nebo.conf` - Nginx server config (serves static site + `rate.json` with no-cache headers)
- `scripts/update_rate.py` - Python updater script (fetches from CoinGecko, writes atomically)
- `infra/cron/nebo-rate.cron` - Cron entry (runs updater every minute)

## Deploy steps (Linux)

1. Copy static site to web root:

   - `/var/www/nebo/assets`

2. Copy updater script:

   - from `scripts/update_rate.py` to `/opt/nebo/update_rate.py`

3. Make script executable:

   - `chmod +x /opt/nebo/update_rate.py`

4. Install cron:

   - `crontab -e`
   - add content from `infra/cron/nebo-rate.cron`

5. Configure Nginx:

   - copy `infra/nginx/nebo.conf` to `/etc/nginx/sites-available/nebo.conf`
   - set your `server_name`
   - enable site and reload Nginx

## Output format

`/var/www/nebo/assets/data/rate.json`:

```json
{
  "pair": "USDT_RUB",
  "rate": 78.1234,
  "source": "coingecko",
  "updated_at": "2026-04-25T17:05:00+00:00",
  "ok": true
}
```

`/var/www/nebo/assets/data/course-page.json`:

```json
{
  "source": "coingecko",
  "updated_at": "2026-04-25T17:05:00+00:00",
  "ok": true,
  "stale": false,
  "pair_rates_updated_at": "2026-04-25T17:05:00+00:00",
  "pair_rates": {
    "USDT_RUB": {
      "label": "USDT/RUB",
      "value": 78.1234,
      "price_decimals": 4
    }
  },
  "charts_updated_at": {
    "USDT_RUB": {
      "1D": "2026-04-25T17:05:00+00:00"
    }
  },
  "charts": {
    "USDT_RUB": {
      "1D": {
        "pair": "USDT_RUB",
        "range": "1D",
        "label": "USDT/RUB",
        "vs_currency": "rub",
        "days": 1,
        "prices": [[1714060800000, 78.12]],
        "market_caps": [],
        "total_volumes": [[1714060800000, 1234567.89]]
      }
    }
  }
}
```

The updater refreshes summary pair rates more frequently than long-range chart snapshots, so the frontend can reuse a single server-side payload without calling CoinGecko directly.

## Margins and admin API (Docker Compose)

- `update_rate.py` reads `/data/margins.json` (fractions 0–0.999), merges spot into **`rate.json`** (`spot`, `rate_sell_usdt`, `rate_buy_usdt_rub`, …) and into **`course-page.json`** `pair_rates.USDT_RUB` (`spot_value` + margined `value`).
- Defaults ship as [`infra/data/margins.defaults.json`](data/margins.defaults.json); the updater bootstraps `/data/margins.json` on first run.
- **`margin-api`** service (`Dockerfile.admin`, FastAPI): `GET/POST /api/margins` без авторизации (при публикации в интернет ограничьте доступ отдельно — VPN, firewall, `allow` в Nginx и т.п.).
- Nginx proxies **`/api/`** to `margin-api`.
- Static admin UI: **`/admin.html`** on the site (`infra/pages/admin.html`).
