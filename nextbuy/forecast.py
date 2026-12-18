"""Learn how fast a household uses things from its order history, and plan the next orders before anything runs out."""

import csv
import io
import re
import statistics as st
from collections import defaultdict
from datetime import date, datetime, timedelta

COLS = {
    "date": ["date", "order date", "order_date", "purchase date", "datetime", "ημερομηνία"],
    "item": ["item", "title", "product", "product name", "description", "name"],
    "quantity": ["quantity", "qty", "units", "ποσότητα"],
    "unit_price": ["unit_price", "unit price", "price", "item total", "total", "amount"],
    "category": ["category", "type"],
    "store": ["store", "seller", "merchant", "shop", "retailer"],
}


def _num(s):
    s = re.sub(r"[^\d,.\-]", "", str(s or ""))
    if s.count(",") and s.count("."):
        s = (
            s.replace(",", "")
            if s.rfind(".") > s.rfind(",")
            else s.replace(".", "").replace(",", ".")
        )
    elif s.count(","):
        s = s.replace(",", ".")
    try:
        return float(s)
    except ValueError:
        return None


def _date(s):
    s = str(s).strip()[:19]
    for f in (
        "%Y-%m-%d",
        "%Y-%m-%dT%H:%M:%S",
        "%Y-%m-%d %H:%M:%S",
        "%d/%m/%Y",
        "%m/%d/%Y",
        "%d.%m.%Y",
        "%b %d, %Y",
        "%d %b %Y",
    ):
        try:
            return datetime.strptime(s, f).date()
        except ValueError:
            pass
    return None


def load_csv(text):
    """Parse an order-history CSV into normalised order rows."""
    rd = csv.DictReader(io.StringIO(text))
    hdr = {h.lower().strip(): h for h in rd.fieldnames or []}
    pick = {k: next((hdr[c] for c in v if c in hdr), None) for k, v in COLS.items()}
    if not pick["date"] or not pick["item"]:
        raise ValueError("CSV needs at least a date and an item/product column.")
    out = []
    for r in rd:
        d = _date(r[pick["date"]])
        it = (r[pick["item"]] or "").strip()
        if not d or not it:
            continue
        out.append(
            {
                "date": d,
                "item": it,
                "quantity": _num(r.get(pick["quantity"])) or 1 if pick["quantity"] else 1,
                "price": _num(r.get(pick["unit_price"])) if pick["unit_price"] else None,
                "category": (r.get(pick["category"]) or "Other").strip()
                if pick["category"]
                else "Other",
                "store": (r.get(pick["store"]) or "").strip() if pick["store"] else "",
            }
        )
    return out


def norm(name):
    """Normalise a product name so variants group together."""
    return re.sub(r"\s+", " ", re.sub(r"[^\w ]", " ", name.lower())).strip()


def items(orders, today=None, lead_days=2, signals=None):
    """Forecast run-out dates and reorder suggestions for every product."""
    today = today or date.today()
    signals = signals or {}
    g = defaultdict(list)
    for o in orders:
        g[norm(o["item"])].append(o)
    out = []
    for k, os_ in g.items():
        os_.sort(key=lambda o: o["date"])
        name = os_[-1]["item"]
        if len(os_) < 3:
            continue  # need two intervals to learn a rhythm
        gaps = [(b["date"] - a["date"]).days for a, b in zip(os_, os_[1:], strict=False)]
        qty = [a["quantity"] for a in os_[:-1]]
        rate = [q / g_ for q, g_ in zip(qty, gaps, strict=False) if g_ > 0]  # units per day
        recent = rate[-4:]
        r = st.mean(recent)
        sd = st.pstdev(gaps[-6:]) if len(gaps) > 1 else gaps[0] * 0.3
        last = os_[-1]
        days_left = last["quantity"] / r - (today - last["date"]).days
        level = max(0.0, min(1.0, days_left * r / last["quantity"])) if last["quantity"] else 0
        if k in signals:
            level = signals[k]
            days_left = level * last["quantity"] / r  # a sensor or the user overrides the estimate
        runout = today + timedelta(days=round(days_left))
        order_by = runout - timedelta(days=lead_days)
        conf = max(0.05, min(0.99, 1 - sd / (st.mean(gaps[-6:]) or 1)))
        prices = [o["price"] for o in os_ if o["price"]]
        out.append(
            {
                "id": k,
                "name": name,
                "category": last["category"],
                "orders": len(os_),
                "every_days": round(st.mean(gaps[-6:]), 1),
                "jitter_days": round(sd, 1),
                "per_order": last["quantity"],
                "rate_per_day": round(r, 4),
                "level": round(level, 2),
                "days_left": round(days_left, 1),
                "runout": runout.isoformat(),
                "order_by": order_by.isoformat(),
                "confidence": round(conf, 2),
                "last_price": prices[-1] if prices else None,
                "median_price": round(st.median(prices), 2) if prices else None,
                "best_price": min(prices) if prices else None,
                "best_store": min(os_, key=lambda o: o["price"] or 1e9)["store"] if prices else "",
                "price_now_vs_median": round(prices[-1] / st.median(prices) - 1, 3)
                if prices
                else None,
                "last_store": last["store"],
                "history": [
                    {"d": o["date"].isoformat(), "q": o["quantity"], "p": o["price"]}
                    for o in os_[-12:]
                ],
                "status": "overdue"
                if days_left < 0
                else "order now"
                if order_by <= today
                else "soon"
                if (order_by - today).days <= 7
                else "ok",
            }
        )
    out.sort(key=lambda i: i["days_left"])
    return out


def baskets(its, today=None, window=6, free_ship=35.0):
    """Group items whose order-by dates fall close together into one order, pulling forward small items to reach free shipping."""
    today = today or date.today()
    due = sorted(
        [
            i
            for i in its
            if i["status"] != "ok" or (date.fromisoformat(i["order_by"]) - today).days <= 30
        ],
        key=lambda i: i["order_by"],
    )
    out = []
    for i in due:
        d = max(today, date.fromisoformat(i["order_by"]))
        b = next((b for b in out if abs((date.fromisoformat(b["date"]) - d).days) <= window), None)
        if not b:
            b = {"date": d.isoformat(), "items": []}
            out.append(b)
        b["items"].append(i)
    for b in out:
        b["date"] = min(
            max(today, date.fromisoformat(x["order_by"])) for x in b["items"]
        ).isoformat()
        b["total"] = round(sum((x["last_price"] or 0) * x["per_order"] for x in b["items"]), 2)
        b["free_shipping"] = b["total"] >= free_ship
        b["reason"] = ", ".join(f"{x['name']} runs out {x['runout']}" for x in b["items"][:3])
    return out


def spend(its, days=90, today=None):
    """Project monthly spend over the next ``days`` days from each item's reorder cycle."""
    today = today or date.today()
    months = defaultdict(float)
    for i in its:
        if not i["last_price"]:
            continue
        d = date.fromisoformat(i["runout"]) - timedelta(days=2)
        while (d - today).days <= days:
            if d >= today:
                months[d.strftime("%Y-%m")] += i["last_price"] * i["per_order"]
            d += timedelta(days=max(1, round(i["every_days"])))
    return [{"month": m, "total": round(v, 2)} for m, v in sorted(months.items())]


def autopilot(its, rules):
    """Which items an agent may order on its own: high confidence, price not above the usual, under a cap. Everything else waits for you."""
    plan = []
    for i in its:
        if i["status"] not in ("order now", "overdue"):
            continue
        reasons = []
        if i["confidence"] < rules.get("min_confidence", 0.75):
            reasons.append(
                f"confidence {i['confidence']:.0%} below {rules.get('min_confidence', 0.75):.0%}"
            )
        if i["price_now_vs_median"] is not None and i["price_now_vs_median"] > rules.get(
            "max_price_rise", 0.08
        ):
            reasons.append(f"price {i['price_now_vs_median']:+.0%} vs usual")
        cost = (i["last_price"] or 0) * i["per_order"]
        if cost > rules.get("max_per_item", 60):
            reasons.append(f"€{cost:.2f} above the €{rules.get('max_per_item', 60)} cap")
        if i["category"] in rules.get("never", []):
            reasons.append(f"{i['category']} always needs you")
        plan.append(
            {
                "item": i["name"],
                "cost": round(cost, 2),
                "auto": not reasons,
                "why": reasons or ["within all rules"],
            }
        )
    return plan
