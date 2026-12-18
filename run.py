"""Nextbuy on http://127.0.0.1:8117 (loopback only). Plans orders; never buys anything itself."""

import json
import os
from datetime import date
from pathlib import Path

import uvicorn
from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.trustedhost import TrustedHostMiddleware
from fastapi.responses import HTMLResponse, PlainTextResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

ROOT = Path(__file__).resolve().parent
os.chdir(ROOT)
from nextbuy import forecast as F  # noqa: E402

DATA = ROOT / "data"
DATA.mkdir(exist_ok=True)
SIG = DATA / "signals.json"
app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
app.add_middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost"])
app.mount("/static", StaticFiles(directory="static"))


@app.middleware("http")
async def guard(request: Request, call_next):
    h = request.headers
    if h.get("sec-fetch-site") in {"cross-site", "same-site"} or (
        "origin" in h and h["origin"] != "http://" + h["host"]
    ):
        return PlainTextResponse("Only same-origin requests are accepted.", 403)
    r = await call_next(request)
    r.headers["Content-Security-Policy"] = (
        "default-src 'self'; style-src 'self' 'unsafe-inline'; script-src 'self' 'unsafe-inline'; "
        "img-src 'self' data:; frame-ancestors 'none'; base-uri 'none'; form-action 'self'; object-src 'none'"
    )
    r.headers["X-Content-Type-Options"] = "nosniff"
    r.headers["Referrer-Policy"] = "no-referrer"
    return r


class Req(BaseModel):
    csv: str = ""
    demo: bool = False
    lead_days: int = 2
    free_shipping: float = 35
    rules: dict = {
        "min_confidence": 0.75,
        "max_price_rise": 0.08,
        "max_per_item": 60,
        "never": ["Health"],
    }
    today: str | None = None


class Signal(BaseModel):
    item: str
    level: float  # 0 = empty, 1 = full (from a smart scale, pantry sensor, or a tap in the app)


def signals():
    return json.loads(SIG.read_text()) if SIG.exists() else {}


@app.get("/", response_class=HTMLResponse)
def index():
    return (ROOT / "pages" / "index.html").read_text(encoding="utf-8")


@app.post("/api/analyze")
def analyze(r: Req):
    text = (ROOT / "samples" / "demo-orders.csv").read_text() if r.demo else r.csv
    try:
        orders = F.load_csv(text)
    except Exception as e:
        raise HTTPException(400, str(e)) from e
    today = (
        date.fromisoformat(r.today) if r.today else (date(2026, 12, 18) if r.demo else date.today())
    )
    its = F.items(orders, today, r.lead_days, signals())
    return {
        "today": today.isoformat(),
        "orders": len(orders),
        "items": its,
        "baskets": F.baskets(its, today, free_ship=r.free_shipping),
        "spend": F.spend(its, 120, today),
        "autopilot": F.autopilot(its, r.rules),
        "skipped": len({F.norm(o["item"]) for o in orders}) - len(its),
    }


@app.post("/api/signal")
def signal(s: Signal):
    d = signals()
    d[F.norm(s.item)] = max(0.0, min(1.0, s.level))
    SIG.write_text(json.dumps(d))
    return {"ok": True, "signals": d}


if __name__ == "__main__":
    print("Nextbuy → http://127.0.0.1:8117")
    uvicorn.run(
        app, host="127.0.0.1", port=int(os.environ.get("NEXTBUY_PORT", "8117")), log_level="warning"
    )
