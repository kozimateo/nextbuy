from datetime import date, timedelta

from nextbuy import forecast as F


def orders(every=10, n=8, qty=1, price=10.0, start=date(2026, 1, 1), name="Coffee"):
    return [
        {
            "date": start + timedelta(days=every * i),
            "item": name,
            "quantity": qty,
            "price": price,
            "category": "Groceries",
            "store": "A",
        }
        for i in range(n)
    ]


def test_learns_rhythm_and_runout():
    o = orders()
    today = o[-1]["date"] + timedelta(days=4)
    i = F.items(o, today)[0]
    assert i["every_days"] == 10 and i["confidence"] > 0.9
    assert i["runout"] == (o[-1]["date"] + timedelta(days=10)).isoformat()
    assert i["status"] in ("order now", "soon")


def test_overdue_and_signal_override():
    o = orders()
    today = o[-1]["date"] + timedelta(days=15)
    assert F.items(o, today)[0]["status"] == "overdue"
    i = F.items(o, o[-1]["date"] + timedelta(days=1), signals={"coffee": 0.1})[0]
    assert i["days_left"] < 2


def test_baskets_group_close_dates():
    o = (
        orders(name="A")
        + orders(name="B", start=date(2026, 1, 3))
        + orders(name="C", every=40, n=4)
    )
    its = F.items(o, date(2026, 3, 12))
    b = F.baskets(its, date(2026, 3, 12))
    assert any(len(x["items"]) >= 2 for x in b)


def test_autopilot_rules():
    its = [
        {
            "name": "X",
            "status": "order now",
            "confidence": 0.9,
            "price_now_vs_median": 0,
            "last_price": 10,
            "per_order": 1,
            "category": "Groceries",
        },
        {
            "name": "Y",
            "status": "order now",
            "confidence": 0.5,
            "price_now_vs_median": 0,
            "last_price": 10,
            "per_order": 1,
            "category": "Groceries",
        },
        {
            "name": "Z",
            "status": "order now",
            "confidence": 0.9,
            "price_now_vs_median": 0.3,
            "last_price": 10,
            "per_order": 1,
            "category": "Groceries",
        },
    ]
    p = F.autopilot(its, {"min_confidence": 0.75, "max_price_rise": 0.08})
    assert [x["auto"] for x in p] == [True, False, False]


def test_csv_formats():
    o = F.load_csv('Order Date,Product Name,Qty,Total\n03/01/2026,Tea,2,"1.234,50"\n')
    assert o[0]["item"] == "Tea" and o[0]["quantity"] == 2 and o[0]["price"] == 1234.5
