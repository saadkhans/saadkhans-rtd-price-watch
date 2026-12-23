"""From raw offers to the records the site is built from.

  enrich()      decide segment, brand, size, unit prices; drop non-RTD items
  Catalog       stable product ids: the same drink at different retailers
                gets the same id, run after run (data/catalog.json)
  score()       best-seller score per product
"""
from __future__ import annotations

import csv
import hashlib
import json
import math
import re
from collections import defaultdict
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from scraper.models import Offer
from scraper.textparse import (brand_name, classify, detect_brand, grams_protein, norm,
                               parse_size, slug, variant_key)

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
SALES_FIELDS = ["ts", "date", "retailer", "product_id", "cluster_id", "hours", "sold",
                "restocked_stores", "stores_compared"]
STOCK_FIELDS = ["ts", "date", "retailer", "product_id", "cluster_id", "stores_total", "stores_in_stock", "units"]
HISTORY_FIELDS = ["date", "retailer", "product_id", "cluster_id", "segment", "brand", "title",
                  "price", "was_price", "per_100ml", "in_stock", "url"]


def now_utc() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


# ------------------------------------------------------------------ enrich

def pretty_title(name: str, brand: str) -> str:
    """Tidy a retailer title for display: single spaces, the brand written
    the brand's way ("GATORADE Lemon Lime" -> "Gatorade Lemon Lime"), and the
    brand added in front when the retailer left it out."""
    title = re.sub(r"\s+", " ", name).strip()
    title = re.sub(rf"(?<![\w]){re.escape(brand)}(?![\w])", brand, title, flags=re.I)
    if norm(brand) not in norm(title):
        title = f"{brand} {title}"
    return title


def enrich(offer: Offer, scraped_at: str) -> dict | None:
    brand_obj = detect_brand(offer.name, offer.brand_raw)
    brand = brand_name(offer.name, offer.brand_raw)
    title = pretty_title(offer.name, brand)
    segment = classify(title, offer.brand_raw, offer.ready_to_drink)
    if not segment:
        return None
    unit_ml, pack = parse_size(title)
    total_ml = unit_ml * pack if unit_ml else None
    d = offer.to_dict()
    d.update(
        title=title,
        brand=brand,
        own=bool(brand_obj and brand_obj.own),
        segment=segment,
        unit_ml=unit_ml,
        pack=pack,
        per_unit=round(offer.price / pack, 2),
        per_100ml=round(offer.price / total_ml * 100, 2) if total_ml else None,
        variant=list(variant_key(title)),
        protein_g=grams_protein(title),
        scraped_at=scraped_at,
    )
    return d


def dedupe(offers: list[dict]) -> list[dict]:
    """One row per retailer listing. A listing found by several searches
    keeps its best (highest) position and remembers every source."""
    best: dict[str, dict] = {}
    for o in offers:
        cur = best.get(o["key"])
        if cur is None:
            o["sources"] = [o["source"]]
            best[o["key"]] = o
            continue
        if o["source"] not in cur["sources"]:
            cur["sources"].append(o["source"])
        if o["rank"] < cur["rank"]:
            o["sources"] = cur["sources"]
            best[o["key"]] = o
    return list(best.values())


# ------------------------------------------------------------------ catalog

class Catalog:
    """data/catalog.json: product clusters and which listing belongs where."""

    def __init__(self, path: Path = DATA / "catalog.json"):
        self.path = path
        if path.exists():
            self.data = json.loads(path.read_text(encoding="utf-8"))
        else:
            self.data = {"clusters": {}, "listings": {}}

    @staticmethod
    def signature(o: dict) -> str:
        ml = int(round(o["unit_ml"])) if o.get("unit_ml") else 0
        return "|".join([slug(o["brand"]), o["segment"], str(ml), str(o["pack"]), "+".join(o["variant"])])

    @staticmethod
    def norm_barcode(code) -> str | None:
        digits = re.sub(r"\D", "", str(code or "")).lstrip("0")
        return digits if len(digits) >= 8 else None

    @staticmethod
    def _same_size(c: dict, o: dict) -> bool:
        if c.get("pack") != o.get("pack"):
            return False
        a, b = c.get("unit_ml"), o.get("unit_ml")
        return not a or not b or abs(a - b) <= 0.05 * max(a, b)

    def assign(self, o: dict, today: str) -> str:
        """Same listing as before -> same product. Otherwise the same barcode
        seen at another retailer -> that product. Otherwise brand, segment,
        volume, pack and flavour decide."""
        listings, clusters = self.data["listings"], self.data["clusters"]
        barcodes = self.data.setdefault("barcodes", {})
        bc = self.norm_barcode(o.get("barcode"))
        cid = listings.get(o["key"])
        if cid in clusters and (clusters[cid].get("segment") != o["segment"]
                                or not self._same_size(clusters[cid], o)):
            cid = None   # the title is now read differently (better parsing): re-match it
        if cid is None or cid not in clusters:
            cid = barcodes.get(bc) if bc else None
            if cid in clusters and not self._same_size(clusters[cid], o):
                cid = None   # a multipack sold under the single bottle's barcode
            if cid is None or cid not in clusters:
                sig = self.signature(o)
                cid = "p" + hashlib.sha1(sig.encode()).hexdigest()[:10]
            listings[o["key"]] = cid
        if bc:
            barcodes.setdefault(bc, cid)
        c = clusters.setdefault(cid, {
            "signature": self.signature(o), "brand": o["brand"], "segment": o["segment"],
            "unit_ml": o["unit_ml"], "pack": o["pack"], "variant": o["variant"],
            "title": o["title"], "first_seen": today,
        })
        c["last_seen"] = today
        retailers = set(c.get("retailers", [])) | {o["retailer"]}
        c["retailers"] = sorted(retailers)
        return cid

    def save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(json.dumps(self.data, indent=1, ensure_ascii=False, sort_keys=True), encoding="utf-8")


# ------------------------------------------------------------------ scoring

def score(offers: list[dict]) -> float:
    """Best-seller score for one product (all its listings).

    position on each retailer's own ranking (top = 1.0, 40th or lower = 0)
    + 1 for every extra retailer that stocks it
    + 2 if a retailer badges it as a best seller
    + 0.5 x log10(review count)
    + 0.75 x log10(units sold in 7 days, where a retailer publishes it)"""
    per_retailer: dict[str, float] = {}
    for o in offers:
        s = max(0.0, 1.0 - o["rank"] / 40.0)
        per_retailer[o["retailer"]] = max(per_retailer.get(o["retailer"], 0.0), s)
    reviews = max((o.get("rating_count") or 0) for o in offers)
    total = sum(per_retailer.values()) + 1.0 * (len(per_retailer) - 1)
    total += 2.0 if any(o.get("is_bestseller") for o in offers) else 0.0
    total += 0.5 * math.log10(1 + reviews)
    sold = max((o.get("sales_7d") or 0) for o in offers)
    total += 0.75 * math.log10(1 + sold)
    return round(total, 3)


# ------------------------------------------------------------------ records

def append_history(offers: list[dict], day: str) -> Path:
    path = DATA / "history" / f"{day[:7]}.csv"
    path.parent.mkdir(parents=True, exist_ok=True)
    existing = set()
    if path.exists():
        with open(path, newline="", encoding="utf-8") as fh:
            existing = {(r["date"], r["retailer"], r["product_id"]) for r in csv.DictReader(fh)}
    new = path.exists()
    with open(path, "a", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=HISTORY_FIELDS)
        if not new:
            w.writeheader()
        for o in offers:
            if (day, o["retailer"], o["product_id"]) in existing:
                continue  # a second run on the same day keeps the first price
            w.writerow({k: o.get(k) for k in HISTORY_FIELDS} | {"date": day})
    return path


def append_stock(offers: list[dict], ts: str) -> Path | None:
    """One row per listing per run, for listings whose retailer publishes
    stock by store (Danube, Tamimi). This is what the shortage view reads."""
    rows = [o for o in offers if o.get("stores_total")]
    if not rows:
        return None
    latest = DATA / "stock" / "latest_stores.json"
    prev, prev_ts = _read_latest_stores(latest)       # before this run's rows are added
    path = DATA / "stock" / f"{ts[:7]}.csv"
    path.parent.mkdir(parents=True, exist_ok=True)
    new = not path.exists()
    with open(path, "a", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=STOCK_FIELDS)
        if new:
            w.writeheader()
        for o in rows:
            w.writerow({k: o.get(k) for k in STOCK_FIELDS} | {"ts": ts, "date": ts[:10]})
    # per-store units (Tamimi): compare with the previous run to count units
    # sold, then keep this run's as the new baseline
    stores = {o["key"]: o["store_units"] for o in offers if o.get("store_units")}
    if stores:
        if prev and prev_ts:
            append_sales(offers, prev, prev_ts, ts)
        latest.write_text(json.dumps({"ts": ts, "stores": stores}, sort_keys=True), encoding="utf-8")
    return path


def _read_latest_stores(path: Path) -> tuple[dict, str | None]:
    if not path.exists():
        return {}, None
    data = json.loads(path.read_text(encoding="utf-8"))
    if "stores" in data and "ts" in data:
        return data["stores"], data["ts"]
    # first format had no time: take it from the last Tamimi stock reading
    last = None
    for f in sorted((DATA / "stock").glob("*.csv")):
        with open(f, newline="", encoding="utf-8") as fh:
            for r in csv.DictReader(fh):
                if r["retailer"] == "tamimi":
                    last = r["ts"]
    return data, last


def units_sold(before: dict, after: dict) -> tuple[int, int, int]:
    """Units that left the shelves between two readings, store by store.
    A store whose count went up was restocked: its sales in between can't be
    seen, so it counts nothing (an undercount, never an overcount from the
    delivery). Returns (sold, restocked stores, stores compared)."""
    sold = restocked = compared = 0
    for store, now in after.items():
        if store not in before:
            continue
        compared += 1
        if now < before[store]:
            sold += before[store] - now
        elif now > before[store]:
            restocked += 1
    return sold, restocked, compared


def append_sales(offers: list[dict], prev: dict, prev_ts: str, ts: str) -> Path | None:
    hours = (datetime.fromisoformat(ts) - datetime.fromisoformat(prev_ts)).total_seconds() / 3600
    if hours <= 0.25:
        return None
    rows = []
    for o in offers:
        before = prev.get(o.get("key"))
        if not o.get("store_units") or not before:
            continue
        sold, restocked, compared = units_sold(before, o["store_units"])
        rows.append({"ts": ts, "date": ts[:10], "retailer": o["retailer"], "product_id": o["product_id"],
                     "cluster_id": o.get("cluster_id"), "hours": round(hours, 2), "sold": sold,
                     "restocked_stores": restocked, "stores_compared": compared})
    if not rows:
        return None
    path = DATA / "sales" / f"{ts[:7]}.csv"
    path.parent.mkdir(parents=True, exist_ok=True)
    new = not path.exists()
    with open(path, "a", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=SALES_FIELDS)
        if new:
            w.writeheader()
        w.writerows(rows)
    return path


def read_sales(days: int = 35) -> list[dict]:
    since = (date.today() - timedelta(days=days)).isoformat()
    rows = []
    for path in sorted((DATA / "sales").glob("*.csv")):
        with open(path, newline="", encoding="utf-8") as fh:
            rows += [r for r in csv.DictReader(fh) if r["date"] >= since]
    return rows


def read_stock(days: int = 35) -> list[dict]:
    since = (date.today() - timedelta(days=days)).isoformat()
    rows = []
    for path in sorted((DATA / "stock").glob("*.csv")):
        with open(path, newline="", encoding="utf-8") as fh:
            rows += [r for r in csv.DictReader(fh) if r["date"] >= since]
    return rows


def read_history(days: int = 120) -> list[dict]:
    since = (date.today() - timedelta(days=days)).isoformat()
    rows = []
    for path in sorted((DATA / "history").glob("*.csv")):
        with open(path, newline="", encoding="utf-8") as fh:
            rows += [r for r in csv.DictReader(fh) if r["date"] >= since]
    return rows


def merge_with_previous(fresh: dict[str, list[dict]], statuses: dict[str, str],
                        max_age_days: int = 7) -> list[dict]:
    """Keep the last good listings of a retailer that failed this run, so one
    blocked site does not empty the page. They keep their own timestamp."""
    path = DATA / "latest_offers.json"
    previous = json.loads(path.read_text(encoding="utf-8")) if path.exists() else []
    cutoff = (datetime.now(timezone.utc) - timedelta(days=max_age_days)).isoformat()
    out = []
    for rid, offers in fresh.items():
        if statuses.get(rid) in ("ok", "partial") and offers:
            out += offers
    good = {rid for rid, offers in fresh.items() if statuses.get(rid) in ("ok", "partial") and offers}
    for o in previous:
        if o["retailer"] not in good and o.get("scraped_at", "") >= cutoff:
            o["stale"] = True
            out.append(o)
    return out


def group_by_cluster(offers: list[dict]) -> dict[str, list[dict]]:
    groups = defaultdict(list)
    for o in offers:
        groups[o["cluster_id"]].append(o)
    return groups
