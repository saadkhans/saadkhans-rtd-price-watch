"""Top sellers, from units sold at Tamimi.

Each run compares every Tamimi store's units with the previous run
(data/sales/*.csv). A fall is counted as units sold; a store that was
restocked in between counts nothing for that period. So the figures are
minimums, and a product restocked often is undercounted more than one that
isn't. Twice-a-day runs keep that gap small.

Sales speed is units sold over the hours covered, over the last 7 days.
Value is that times the listing's Tamimi price; litres is units times pack
size times volume, so 4-packs and single cans compare fairly.
"""
from __future__ import annotations

from collections import defaultdict
from datetime import date, timedelta

MIN_HOURS = 6     # less than this and one delivery or one big order dominates


def listing_rates(rows: list[dict], days: int = 7, today: str | None = None) -> dict[str, dict]:
    since = (date.fromisoformat(today) if today else date.today()) - timedelta(days=days)
    acc = defaultdict(lambda: {"sold": 0.0, "hours": 0.0, "restocked": 0, "compared": 0})
    for r in rows:
        if r["date"] < since.isoformat():
            continue
        a = acc[f'{r["retailer"]}:{r["product_id"]}']
        a["sold"] += float(r["sold"])
        a["hours"] += float(r["hours"])
        a["restocked"] += int(r["restocked_stores"])
        a["compared"] += int(r["stores_compared"])
    out = {}
    for key, a in acc.items():
        if a["hours"] < MIN_HOURS:
            continue
        out[key] = {"per_day": round(a["sold"] / a["hours"] * 24, 1), "hours": round(a["hours"], 1),
                    "restock_share": round(a["restocked"] / a["compared"], 2) if a["compared"] else None}
    return out


def product_sales(group: list[dict], rates: dict[str, dict]) -> dict | None:
    """Sales for one product (its Tamimi listings)."""
    measured = [(o, rates[o["key"]]) for o in group if o.get("key") in rates]
    if not measured:
        return None
    per_day = sum(r["per_day"] for _, r in measured)
    value = sum(r["per_day"] * o["price"] for o, r in measured)
    litres = sum(r["per_day"] * (o.get("pack") or 1) * (o.get("unit_ml") or 0) / 1000 for o, r in measured)
    return {
        "per_day": round(per_day, 1),
        "sar_per_day": round(value),
        "litres_per_day": round(litres, 1) if litres else None,
        "hours": max(r["hours"] for _, r in measured),
        "restock_share": max((r["restock_share"] or 0) for _, r in measured),
    }


def rank_segments(products: list[dict]) -> dict[str, dict]:
    """Rank products with sales inside their segment by value; add each one's
    share of the segment's measured sales. Returns per-segment totals."""
    by_seg = defaultdict(list)
    for p in products:
        if p.get("sales"):
            by_seg[p["segment"]].append(p)
    totals = {}
    for seg, ps in by_seg.items():
        ps.sort(key=lambda p: (-p["sales"]["sar_per_day"], -p["sales"]["per_day"]))
        total = sum(p["sales"]["sar_per_day"] for p in ps)
        units = sum(p["sales"]["per_day"] for p in ps)
        for i, p in enumerate(ps, 1):
            p["sales"]["rank"] = i
            p["sales"]["share"] = round(p["sales"]["sar_per_day"] / total, 3) if total else 0
            p["sales"]["unit_share"] = round(p["sales"]["per_day"] / units, 3) if units else 0
        totals[seg] = {"products": len(ps), "sar_per_day": round(total), "units_per_day": round(units, 1)}
    return totals
