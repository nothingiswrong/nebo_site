from contextlib import asynccontextmanager

from fastapi import FastAPI
from starlette.middleware.sessions import SessionMiddleware

from app.config import settings
from app.routers import auth, margins


@asynccontextmanager
async def lifespan(app: FastAPI):
    import asyncio

    from app.services.rate_updater import (
        RateUpdaterState,
        bootstrap_files,
        hydrate_state_from_disk,
        run_tick_blocking,
    )

    bootstrap_files()
    app.state.updater_state = RateUpdaterState()
    hydrate_state_from_disk(app.state.updater_state)

    async def worker():
        while True:
            await asyncio.to_thread(run_tick_blocking, app.state.updater_state)

    task = asyncio.create_task(worker())
    yield
    task.cancel()
    try:
        await task
    except asyncio.CancelledError:
        pass


app = FastAPI(title="Nebo API", lifespan=lifespan)

app.add_middleware(
    SessionMiddleware,
    secret_key=settings.session_secret_key,
    session_cookie=settings.session_cookie_name,
    https_only=settings.session_https_only,
    same_site="lax",
)

app.include_router(auth.router)
app.include_router(margins.router)
