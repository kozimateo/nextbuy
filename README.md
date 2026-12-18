<h1 align="center">next<b>buy</b></h1>
<p align="center"><b>Orders before you run out.</b><br>Nextbuy learns how fast your household goes through each product from your order history, predicts the day it runs out, groups the next orders to hit free shipping, and tells you exactly what an AI agent could safely reorder on its own.</p>

![Nextbuy: runway per item and the next order](docs/hero.webp)

## How it thinks

- **Rhythm.** For every product bought at least three times it learns the interval between orders, the quantity per order and the usage rate per day, with a confidence score from how regular you are.
- **Runway.** It estimates how much is left today and the run-out date, and marks the last day to order, including delivery time.
- **Signals.** A smart scale, pantry sensor or one tap in an app can override the estimate: `POST /api/signal {"item": "Coffee beans 1kg", "level": 0.2}`.
- **Planned orders.** Items whose order-by dates fall within a few days of each other become one order. Each order shows its total, whether it reaches free shipping, a "+15% vs usual" warning when a price has risen, and the store where the item was cheapest.
- **Autopilot rules.** Set a minimum confidence, a maximum price rise, a cap per item and categories that always need you (health, for example). Nextbuy lists what an agent may auto-order and why everything else waits. **It never buys anything itself;** connect your own agent or shop API to act on the plan.
- **Spend ahead.** Expected monthly spend for the next four months.

![Planned orders, autopilot decisions and spend forecast](docs/plan.webp)

## Run

```sh
pip install -r requirements.txt
python run.py          # http://127.0.0.1:8117 · "Use demo household" or load your CSV
python -m pytest -q
```

CSV columns are matched by name: date (`Order Date`, `date`…), item (`Product Name`, `title`…), quantity, price, category and store. Amazon order-history exports, supermarket e-receipts and spreadsheets all work, with European and US number and date formats.

`samples/demo-orders.csv` is a generated household of 12 products and 209 orders over 18 months.

## Privacy

Everything runs on your machine. Order history never leaves it.

[AGPL-3.0](LICENSE)
