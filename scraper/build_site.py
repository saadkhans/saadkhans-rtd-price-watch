"""Build docs/data.json (what the demo site shows) from the records.

    python -m scraper.build_site
"""
from __future__ import annotations

import csv
import json
from collections import defaultdict
from datetime import date, timedelta
from pathlib import Path

import yaml

from scraper.pipeline import DATA, group_by_cluster, now_utc, read_history, read_sales, read_stock, score
from scraper.sales import listing_rates, product_sales, rank_segments
from scraper.shortage import STATUS_ORDER, assess, listing_series

ROOT = Path(__file__).resolve().parent.parent
DOCS = ROOT / "docs"
CSV_FIELDS = ["segment", "rank", "brand", "title", "retailer", "price", "was_price", "pack",
              "unit_ml", "per_100ml", "in_stock", "seller", "url", "scraped_at"]
SALES_CSV_FIELDS = ["segment", "rank", "brand", "title", "pack", "unit_ml", "units_per_day", "sar_per_day",
                    "litres_per_day", "share_of_segment_value", "tamimi_price", "hours_measured", "stock_status"]
STOCK_CSV_FIELDS = ["status", "segment", "brand", "title", "pack", "unit_ml", "stores_in_stock", "stores_total",
                    "availability", "change_7d", "tamimi_units", "units_per_day", "days_left", "readings", "why"]


def _offer_view(o: dict, names: dict) -> dict:
    return {
        "retailer": o["retailer"],
        "retailer_name": names.get(o["retailer"], o["retailer"]),
        "name": o["name"],
        "price": o["price"],
        "was_price": o.get("was_price"),
        "per_100ml": o.get("per_100ml"),
        "url": o["url"],
        "in_stock": o.get("in_stock", True),
        "seller": o.get("seller"),
        "stale": bool(o.get("stale")),
        "scraped_at": o.get("scraped_at"),
    }


def build() -> dict:
    landscape = yaml.safe_load((ROOT / "config" / "landscape.yml").read_text(encoding="utf-8"))
    retailers_cfg = yaml.safe_load((ROOT / "config" / "retailers.yml").read_text(encoding="utf-8"))["retailers"]
    names = {rid: r.get("name", rid) for rid, r in retailers_cfg.items()}

    offers_path = DATA / "latest_offers.json"
    offers = json.loads(offers_path.read_text(encoding="utf-8")) if offers_path.exists() else []
    run_path = DATA / "runs" / "latest.json"
    run = json.loads(run_path.read_text(encoding="utf-8")) if run_path.exists() else {}

    # daily lowest price per product, last 90 days. History rows are joined
    # to products through each listing's current product id, so a catalog
    # rebuild never loses history.
    catalog_path = DATA / "catalog.json"
    listing_to_product = (json.loads(catalog_path.read_text(encoding="utf-8")).get("listings", {})
                          if catalog_path.exists() else {})
    series: dict[str, dict[str, float]] = defaultdict(dict)
    for r in read_history(90):
        r["cluster_id"] = listing_to_product.get(f'{r["retailer"]}:{r["product_id"]}', r["cluster_id"])
        try:
            p = float(r["price"])
        except (TypeError, ValueError):
            continue
        if r.get("in_stock") == "False":
            continue
        cur = series[r["cluster_id"]].get(r["date"])
        series[r["cluster_id"]][r["date"]] = p if cur is None else min(cur, p)

    stock_rows = read_stock(35)
    stock_series = listing_series(stock_rows)
    sales_rows = read_sales(35)
    rates = listing_rates(sales_rows)

    week_ago = (date.today() - timedelta(days=7)).isoformat()
    products = []
    for cid, group in group_by_cluster(offers).items():
        available = [o for o in group if o.get("in_stock", True)] or group
        best = min(available, key=lambda o: o["price"])
        lead = min(group, key=lambda o: (o["rank"], o["retailer"]))   # best-named listing
        image = next((o["image"] for o in sorted(group, key=lambda o: o["rank"]) if o.get("image")), None)
        hist = sorted(series.get(cid, {}).items())
        older = [p for d, p in hist if d <= week_ago]
        prices = [o["price"] for o in available]
        products.append({
            "id": cid,
            "segment": best["segment"],
            "brand": best["brand"],
            "own": any(o.get("own") for o in group),
            "title": lead["title"],
            "image": image,
            "unit_ml": best.get("unit_ml"),
            "pack": best.get("pack", 1),
            "protein_g": next((o["protein_g"] for o in group if o.get("protein_g")), None),
            "score": score(group),
            "bestseller_badge": any(o.get("is_bestseller") for o in group),
            "rating": max((o.get("rating") or 0) for o in group) or None,
            "reviews": max((o.get("rating_count") or 0) for o in group) or None,
            "best": _offer_view(best, names),
            "spread": round(max(prices) - min(prices), 2) if len(prices) > 1 else 0,
            "retailer_count": len({o["retailer"] for o in group}),
            "offers": [_offer_view(o, names) for o in sorted(group, key=lambda o: (not o.get("in_stock", True), o["price"]))],
            "history": [[d, p] for d, p in hist],
            "change_7d": round(best["price"] - older[-1], 2) if older else None,
            "stock": assess([o for o in group if not o.get("stale")], stock_series, rates=rates),
            "sales": product_sales([o for o in group if not o.get("stale")], rates),
        })

    # rank inside each segment by best-seller score
    by_seg = defaultdict(list)
    for p in products:
        by_seg[p["segment"]].append(p)
    for seg_products in by_seg.values():
        seg_products.sort(key=lambda p: (-p["score"], p["best"]["price"]))
        for i, p in enumerate(seg_products, 1):
            p["rank"] = i

    segments = [{"id": sid, **s, "count": len(by_seg.get(sid, []))} for sid, s in landscape["segments"].items()]
    sales_totals = rank_segments(products)
    sales_stamps = sorted({r["ts"] for r in sales_rows})
    sales_meta = {
        "segments": sales_totals,
        "products": sum(t["products"] for t in sales_totals.values()),
        "first": sales_stamps[0] if sales_stamps else None,
        "hours": max((r["hours"] for r in rates.values()), default=0),
    }
    tracked = [p for p in products if p["stock"]]
    counts = {k: sum(1 for p in tracked if p["stock"]["status"] == k) for k in STATUS_ORDER}
    stamps = sorted({r["ts"] for r in stock_rows})
    stock_meta = {
        "tracked": len(tracked),
        "counts": counts,
        "first_reading": stamps[0] if stamps else None,
        "readings": len(stamps),
        "days": len({t[:10] for t in stamps}),
    }
    site = {
        "generated_at": now_utc(),
        "run": run,
        "segments": segments,
        "stock": stock_meta,
        "sales": sales_meta,
        "retailers": [{"id": rid, "name": names[rid],
                       "status": (run.get("retailers", {}).get(rid) or {}).get("status", "not run"),
                       "listings": sum(1 for o in offers if o["retailer"] == rid)}
                      for rid in retailers_cfg],
        "products": sorted(products, key=lambda p: (p["segment"], p["rank"])),
    }
    DOCS.mkdir(parents=True, exist_ok=True)
    (DOCS / "data.json").write_text(json.dumps(site, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")

    with open(DOCS / "latest.csv", "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=CSV_FIELDS)
        w.writeheader()
        for p in site["products"]:
            for o in p["offers"]:
                w.writerow({"segment": p["segment"], "rank": p["rank"], "brand": p["brand"], "title": p["title"],
                            "retailer": o["retailer_name"], "price": o["price"], "was_price": o["was_price"],
                            "pack": p["pack"], "unit_ml": p["unit_ml"], "per_100ml": o["per_100ml"],
                            "in_stock": o["in_stock"], "seller": o["seller"], "url": o["url"],
                            "scraped_at": o["scraped_at"]})

    with open(DOCS / "stock.csv", "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=STOCK_CSV_FIELDS)
        w.writeheader()
        for p in sorted(tracked, key=lambda p: (STATUS_ORDER[p["stock"]["status"]], -p["stock"]["risk"])):
            st = p["stock"]
            w.writerow({"status": st["status"], "segment": p["segment"], "brand": p["brand"], "title": p["title"],
                        "pack": p["pack"], "unit_ml": p["unit_ml"], "stores_in_stock": st["stores_in_stock"],
                        "stores_total": st["stores_total"], "availability": st["availability"],
                        "change_7d": st["change_7d"], "tamimi_units": st["units"], "units_per_day": st["per_day"],
                        "days_left": st["days_left"], "readings": st["readings"], "why": "; ".join(st["reasons"])})

    with open(DOCS / "top_sellers.csv", "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=SALES_CSV_FIELDS)
        w.writeheader()
        for p in sorted((p for p in products if p["sales"]), key=lambda p: (p["segment"], p["sales"]["rank"])):
            sa = p["sales"]
            tam = next((o["price"] for o in p["offers"] if o["retailer"] == "tamimi"), None)
            w.writerow({"segment": p["segment"], "rank": sa["rank"], "brand": p["brand"], "title": p["title"],
                        "pack": p["pack"], "unit_ml": p["unit_ml"], "units_per_day": sa["per_day"],
                        "sar_per_day": sa["sar_per_day"], "litres_per_day": sa["litres_per_day"],
                        "share_of_segment_value": sa["share"], "tamimi_price": tam, "hours_measured": sa["hours"],
                        "stock_status": (p["stock"] or {}).get("status")})
    return site


if __name__ == "__main__":
    s = build()
    print(f"site data: {len(s['products'])} products in {len(s['segments'])} segments; "
          f"stock tracked for {s['stock']['tracked']}: {s['stock']['counts']}; "
          f"sales measured for {s['sales']['products']}")
