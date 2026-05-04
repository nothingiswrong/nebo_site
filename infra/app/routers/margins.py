import asyncio

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, Field

from app.deps import require_session
from app.margins import read_margins_percent_response, save_margins_percent
from app.services.rate_updater import RateUpdaterState, recompute_outputs_with_current_margins, run_single_cycle

router = APIRouter(prefix="/api", tags=["margins"])


class MarginsPercent(BaseModel):
    USDT_RUB: float = Field(ge=0, le=100)
    RUB_USDT: float = Field(ge=0, le=100)


def _updater_state(request: Request) -> RateUpdaterState:
    return request.app.state.updater_state


@router.get("/margins")
async def get_margins(_request: Request, _auth: None = Depends(require_session)):
    return read_margins_percent_response()


@router.post("/margins")
async def post_margins(
    body: MarginsPercent,
    request: Request,
    _auth: None = Depends(require_session),
):
    save_margins_percent(body.USDT_RUB, body.RUB_USDT)
    await asyncio.to_thread(recompute_outputs_with_current_margins, request.app.state.updater_state)
    return {"ok": True}


@router.post("/admin/refresh-rates")
async def refresh_rates(
    request: Request,
    _auth: None = Depends(require_session),
):
    await asyncio.to_thread(run_single_cycle, _updater_state(request))
    return {"ok": True}
