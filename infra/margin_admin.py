import json
import os
import tempfile
from datetime import datetime, timezone

from fastapi import FastAPI
from pydantic import BaseModel, Field

MARGINS_PATH = os.environ.get("MARGINS_PATH", "/data/margins.json")

app = FastAPI(title="Nebo margins API", docs_url=None, redoc_url=None)


def atomic_write(path: str, data: dict) -> None:
    directory = os.path.dirname(path)
    if directory:
        os.makedirs(directory, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=directory or ".")

    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump(data, handle, ensure_ascii=False)
            handle.flush()
            os.fsync(handle.fileno())
        os.chmod(tmp, 0o644)
        os.replace(tmp, path)
    finally:
        if os.path.exists(tmp):
            os.remove(tmp)


class MarginsPercent(BaseModel):
    USDT_RUB: float = Field(ge=0, le=100, description="Margin %% when selling USDT for RUB")
    RUB_USDT: float = Field(ge=0, le=100, description="Margin %% when buying USDT with RUB")


def percent_to_fraction(percent: float) -> float:
    return max(0.0, min(float(percent) / 100.0, 0.999))


@app.get("/api/margins")
def get_margins():
    if not os.path.exists(MARGINS_PATH):
        return {
            "USDT_RUB": 10.0,
            "RUB_USDT": 5.0,
            "updated_at": None,
            "updated_by": None,
        }
    with open(MARGINS_PATH, encoding="utf-8") as handle:
        raw = json.load(handle)
    return {
        "USDT_RUB": float(raw.get("USDT_RUB", 0.1)) * 100,
        "RUB_USDT": float(raw.get("RUB_USDT", 0.05)) * 100,
        "updated_at": raw.get("updated_at"),
        "updated_by": raw.get("updated_by"),
    }


@app.post("/api/margins")
def post_margins(body: MarginsPercent):
    data = {
        "USDT_RUB": percent_to_fraction(body.USDT_RUB),
        "RUB_USDT": percent_to_fraction(body.RUB_USDT),
        "updated_at": datetime.now(timezone.utc).isoformat(),
        "updated_by": "admin",
    }
    atomic_write(MARGINS_PATH, data)
    return {"ok": True}
