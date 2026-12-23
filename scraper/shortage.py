"""Which products are running short, or about to.

Two retailers publish stock by store:

  Danube   in stock / out of stock at each of its ~96 stores
  Tamimi   units on hand at each of its ~38 stores and warehouses

From the readings recorded every run (data/stock/*.csv) this works out, per
product:

  availability   share of stores that have it now (Danube + Tamimi)
  trend          the same share 7 days ago, or at the first reading
  sell-down      how fast Tamimi's units are falling (restocks ignored)
  days left      Tamimi units now / sell-down per day

and gives each product a status:

  out      no store that carries it has any
  short    in stock at fewer than half of the stores that carry it
  falling  availability down 15+ points, or under 7 days of Tamimi stock left
  watch    in stock at under 75% of stores, or under 14 days left
  ok       none of the above

A forecast needs history: sell-down needs two readings at least 10 hours
apart, and the 7-day trend needs a week of runs.
"""
from __future__ import annotations

from collections import defaultdict
from datetime import date, datetime, timedelta

STATUS_ORDER = {"out": 0, "short": 1, "falling": 2, "watch": 3, "ok": 4}
NAMES = {"danube": "Danube", "tamimi": "Tamimi"}


def _ts(s: str) -> datetime:
    return datetime.fromisoformat(s.replace("Z", "+00:00"))


def _int(v) -> int | None:
    try:
        return int(float(v))
    except (TypeError, ValueError):
        return None


def listing_series(stock_rows: list[dict]) -> dict[str, list[dict]]:
    series = defaultdict(list)
    for r in stock_rows:
        series[f'{r["retailer"]}:{r["product_id"]}'].append({
            "ts": r["ts"], "date": r["date"], "total": _int(r["stores_total"]),
            "in": _int(r["stores_in_stock"]), "units": _int(r["units"])})
    for rows in series.values():
        rows.sort(key=lambda x: x["ts"])
    return series


def sell_down(rows: list[dict], days: int = 7) -> tuple[float | None, bool]:
    """Units sold per day over the last `days`, counting only falls (a
    restock is not negative sales). Returns (per day or None, restocked)."""
    pts = [r for r in rows if r["units"] is not None]
    if len(pts) < 2:
        return None, False
    end = _ts(pts[-1]["ts"])
    pts = [r for r in pts if _ts(r["ts"]) >= end - timedelta(days=days)]
    if len(pts) < 2:
        return None, False
    span = (_ts(pts[-1]["ts"]) - _ts(pts[0]["ts"])).total_seconds() / 86400
    if span < 10 / 24:
        return None, False
    drops, restocked = 0, False
    for a, b in zip(pts, pts[1:]):
        if b["units"] < a["units"]:
            drops += a["units"] - b["units"]
        elif b["units"] > a["units"] * 1.05:
            restocked = True
    return drops / span, restocked


def assess(group: list[dict], series: dict[str, list[dict]], today: str | None = None,
           rates: dict[str, dict] | None = None) -> dict | None:
    """Stock view for one product (all its listings). `rates` are units sold
    per day counted store by store (scraper/sales.py); where a listing has
    one it is used for days left, as it isn't hidden by restocks elsewhere."""
    today = today or date.today().isoformat()
    tracked = [o for o in group if o.get("stores_total")]
    if not tracked:
        return None

    by_retailer, units_now, per_day, restocked = [], 0, 0.0, False
    have_units = have_rate = False
    for o in tracked:
        entry = {"retailer": o["retailer"], "name": NAMES.get(o["retailer"], o["retailer"]),
                 "in": o.get("stores_in_stock") or 0, "total": o["stores_total"]}
        if o.get("units") is not None:
            have_units = True
            units_now += o["units"]
            entry["units"] = o["units"]
            measured = (rates or {}).get(o["key"])
            if measured:
                rate, rs = measured["per_day"], bool(measured.get("restock_share"))
            else:
                rate, rs = sell_down(series.get(o["key"], []))
            restocked |= rs
            if rate is not None:
                have_rate = True
                per_day += rate
                entry["per_day"] = round(rate, 1)
        by_retailer.append(entry)

    total = sum(e["total"] for e in by_retailer)
    instock = sum(e["in"] for e in by_retailer)
    availability = instock / total if total else None

    # daily availability across the product's listings (last reading each day)
    daily = defaultdict(lambda: [0, 0])
    for o in tracked:
        last_by_day = {}
        for r in series.get(o["key"], []):
            last_by_day[r["date"]] = r
        for d, r in last_by_day.items():
            if r["total"]:
                daily[d][0] += r["in"] or 0
                daily[d][1] += r["total"]
    history = [[d, round(v[0] / v[1], 3)] for d, v in sorted(daily.items()) if v[1]]

    week_ago = (date.fromisoformat(today) - timedelta(days=7)).isoformat()
    older = [h for h in history if h[0] <= week_ago]
    baseline = older[-1] if older else (history[0] if len(history) >= 2 and history[0][0] < today else None)
    change = round(availability - baseline[1], 3) if baseline and availability is not None else None

    days_left = round(units_now / per_day, 1) if have_units and have_rate and per_day > 0 else None

    if availability == 0:
        status = "out"
    elif availability is not None and availability < 0.5:
        status = "short"
    elif (change is not None and change <= -0.15) or (days_left is not None and days_left < 7):
        status = "falling"
    elif (availability is not None and availability < 0.75) or (days_left is not None and days_left < 14):
        status = "watch"
    else:
        status = "ok"

    reasons = []
    for e in by_retailer:
        line = f'In stock at {e["in"]} of {e["total"]} {e["name"]} stores'
        if "units" in e:
            line += f', {e["units"]:,} units on hand'
        reasons.append(line)
    if change is not None and abs(change) >= 0.05:
        since = "a week ago" if older else f"on {baseline[0]}"
        word = "down" if change < 0 else "up"
        reasons.append(f"Availability {word} from {round(baseline[1] * 100)}% of stores {since}")
    if have_rate:
        if per_day > 0:
            reasons.append(f"Tamimi selling about {per_day:,.0f} units a day"
                           + (f", roughly {days_left:g} days left at that pace" if days_left is not None else ""))
        else:
            reasons.append("Tamimi stock not falling")
    if restocked:
        reasons.append("Some Tamimi stores restocked in the last week")

    risk = (1 - (availability or 0)) * 100
    risk += max(0.0, -(change or 0)) * 100
    if days_left is not None:
        risk += max(0.0, 14 - days_left) * 4

    return {
        "status": status,
        "risk": round(risk, 1),
        "availability": round(availability, 3) if availability is not None else None,
        "stores_in_stock": instock,
        "stores_total": total,
        "change_7d": change,
        "units": units_now if have_units else None,
        "per_day": round(per_day, 1) if have_rate else None,
        "days_left": days_left,
        "by_retailer": by_retailer,
        "history": history[-30:],
        "reasons": reasons,
        "readings": max((len(series.get(o["key"], [])) for o in tracked), default=0),
    }
