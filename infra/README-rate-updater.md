# Rate updater и маржа (Nebo)

Инфраструктура для серверного обновления курса USDT/RUB (CoinGecko), сборки `rate.json` и `course-page.json`, а также настройки маржи через админку.

## Архитектура (Docker Compose)

Один процесс **`margin-api`** (FastAPI + Uvicorn):

- Фоновый цикл на `asyncio` вызывает обновление курсов в потоке (`asyncio.to_thread`), чтобы блокирующие HTTP-запросы не стопорили event loop.
- Пишет в том же volume **`/data`**: `rate.json`, `course-page.json`, `margins.json` (последний подтягивается из дефолтов при первом запуске).
- Сессионная авторизация для API маржи: **`POST /api/login`**, **`POST /api/logout`**, cookie (не JWT). Админка шлёт запросы с **`credentials: "include"`**.

Переменные окружения (важные):

| Переменная | Описание |
|------------|----------|
| `ADMIN_USERNAME`, `ADMIN_PASSWORD` | Вход в админку |
| `SESSION_SECRET_KEY` | Подпись cookie-сессии (обязательно смените в проде) |
| `SESSION_HTTPS_ONLY` | `true` / `1` — cookie только по HTTPS |
| `SESSION_COOKIE_NAME` | Имя cookie (по умолчанию `nebo_session`) |
| `UPDATE_INTERVAL_SEC` | Интервал цикла обновления курсов (сек) |
| `PAIR_RATES_TTL` | Пауза между запросами `pair_rates` в сек (**`0`** — каждый цикл, по умолчанию; было расхождение с `rate.json`, если ставить большое значение) |
| `MARGINS_PATH` | Путь к `margins.json` (в Docker: `/data/margins.json`) |
| `MARGINS_DEFAULTS_FILE` | Дефолты при первом запуске (в образе: `/app/data/margins.defaults.json`) |

**`nginx`** раздаёт статику из `infra/pages`, монтирует `/data` как JSON под префиксом `/data/` и проксирует **`/api/`** на `margin-api:8000`.

Статическая админка: **`/admin.html`** (`infra/pages/admin.html`).

После **`POST /api/margins`** сервер сразу пересчитывает **`rate.json`** и **`pair_rates`** в **`course-page.json`** по текущему споту (без ожидания фонового цикла). Спот с CoinGecko по-прежнему подтягивает цикл или **`POST /api/admin/refresh-rates`** (после входа).

## Файлы

- `infra/nginx/nebo.conf` — конфиг Nginx (статика + `/api/` + `*.json` без кэша)
- `infra/app/` — приложение FastAPI (фоновый updater, маршруты логина и маржи)
- `infra/data/margins.defaults.json` — начальные доли маржи для bootstrap на `/data/margins.json`
- `infra/docker-compose.yml` — `margin-api` + `nginx`
- `infra/cron/nebo-rate.cron` — заглушка-комментарий (отдельный cron для скрипта не используется)

## Выходные JSON

`/data/rate.json` — сводный курс с маржой; `/data/course-page.json` — `pair_rates`, графики и метаданные для страницы курсов.

Формат совместим с прежним контрактом фронтенда (`pair_rates`, `charts`, поля `spot` / маржинные поля в `rate.json`).

## Маржи и API

- На диске **`margins.json`** хранит доли **0…0.999** (`USDT_RUB`, `RUB_USDT`).
- **`GET/POST /api/margins`** принимают и отдают **проценты 0–100**; без активной сессии — **401**.
- Nginx по-прежнему может дополнительно ограничить доступ по IP или VPN.
