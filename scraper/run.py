"""Scrape every enabled retailer and record what was found.

    python -m scraper.run                 # all enabled retailers
    python -m scraper.run --only noon     # one retailer
    python -m scraper.run --headed        # watch the browser (local runs)

Writes:
    data/latest_offers.json   every tracked listing, newest known price
    data/catalog.json         product ids shared across retailers
    data/history/YYYY-MM.csv  one row per listing per day
    data/runs/latest.json     what happened on this run, per retailer
"""
from __future__ import annotations

import argparse
import asyncio
import json
import logging
import os
import time
from datetime import date
from pathlib import Path

import yaml

from scraper.adapters import ADAPTERS
from scraper.adapters.base import RunStats
from scraper.browser import Blocked, BrowserSession
from scraper.pipeline import (DATA, Catalog, append_history, append_stock, dedupe, enrich,
                              merge_with_previous, now_utc)

ROOT = Path(__file__).resolve().parent.parent
log = logging.getLogger("scraper")
RETAILER_TIMEOUT = 15 * 60


def load_config() -> dict:
    with open(ROOT / "config" / "retailers.yml", encoding="utf-8") as fh:
        return yaml.safe_load(fh)


async def scrape_retailer(context, adapter, stats: RunStats) -> list:
    session = BrowserSession(context, adapter.id, adapter.origin, delay=adapter.delay)
    try:
        await session.open()
        offers = await adapter.collect(session, stats)
        stats.status = "partial" if stats.errors else "ok"
        return offers
    except Blocked as exc:
        stats.status = "blocked"
        stats.errors.append(str(exc)[:500])
        log.warning("%s blocked: %s", adapter.id, exc)
        return []
    except Exception as exc:  # noqa: BLE001 - one retailer must not stop the others
        stats.status = "error"
        stats.errors.append(f"{type(exc).__name__}: {str(exc)[:500]}")
        log.exception("%s failed", adapter.id)
        return []
    finally:
        stats.requests = session.requests
        try:
            await session.close()
        except Exception:  # noqa: BLE001
            pass


async def scrape(cfg: dict, only: list[str] | None, headed: bool) -> tuple[dict, dict]:
    from playwright.async_api import async_playwright

    defaults = cfg.get("defaults", {})
    shared = cfg.get("queries", [])
    adapters, stats = [], {}
    for rid, rcfg in cfg["retailers"].items():
        if only and rid not in only:
            continue
        if not rcfg.get("enabled", True):
            stats[rid] = RunStats(status="disabled")
            continue
        adapters.append(ADAPTERS[rid](rcfg, shared, defaults))
        stats[rid] = RunStats()

    results: dict[str, list] = {}
    async with async_playwright() as p:
        # RTD_CHROME lets a local run use an installed Chrome instead of
        # Playwright's own download.
        browser = await p.chromium.launch(headless=not headed,
                                          executable_path=os.environ.get("RTD_CHROME") or None)
        context = await browser.new_context(locale="en-US", timezone_id="Asia/Riyadh",
                                            viewport={"width": 1366, "height": 900})

        async def one(adapter):
            t0 = time.monotonic()
            try:
                results[adapter.id] = await asyncio.wait_for(
                    scrape_retailer(context, adapter, stats[adapter.id]), RETAILER_TIMEOUT)
            except asyncio.TimeoutError:
                stats[adapter.id].status = "error"
                stats[adapter.id].errors.append("timed out")
                results[adapter.id] = []
            stats[adapter.id].seconds = round(time.monotonic() - t0)

        await asyncio.gather(*(one(a) for a in adapters))
        await browser.close()
    return results, stats


def record(results: dict, stats: dict) -> dict:
    scraped_at = now_utc()
    today = date.today().isoformat()
    catalog = Catalog()

    fresh: dict[str, list[dict]] = {}
    for rid, offers in results.items():
        stats[rid].offers = len(offers)
        enriched = [e for o in offers if (e := enrich(o, scraped_at))]
        enriched = dedupe(enriched)
        for e in enriched:
            e["cluster_id"] = catalog.assign(e, today)
        fresh[rid] = enriched
        stats[rid].tracked = len(enriched)

    statuses = {rid: s.status for rid, s in stats.items()}
    merged = merge_with_previous(fresh, statuses)
    for o in merged:   # carried-over listings from older files may lack a cluster
        if not o.get("cluster_id"):
            o["cluster_id"] = catalog.assign(o, today)

    DATA.mkdir(parents=True, exist_ok=True)
    fresh_rows = [o for rid in fresh for o in fresh[rid]]
    append_stock(fresh_rows, scraped_at)
    for o in merged:
        o.pop("store_units", None)      # kept in data/stock/latest_stores.json instead
    (DATA / "latest_offers.json").write_text(json.dumps(merged, indent=1, ensure_ascii=False), encoding="utf-8")
    catalog.save()
    append_history(fresh_rows, today)

    run = {
        "finished_at": now_utc(),
        "date": today,
        "retailers": {rid: {k: v for k, v in vars(s).items()} for rid, s in stats.items()},
        "tracked_listings": len(merged),
        "products": len({o["cluster_id"] for o in merged}),
    }
    runs = DATA / "runs"
    runs.mkdir(parents=True, exist_ok=True)
    (runs / "latest.json").write_text(json.dumps(run, indent=1, ensure_ascii=False), encoding="utf-8")
    (runs / f"{today}.json").write_text(json.dumps(run, indent=1, ensure_ascii=False), encoding="utf-8")
    return run


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--only", nargs="*", help="retailer ids to run")
    ap.add_argument("--headed", action="store_true")
    args = ap.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")

    results, stats = asyncio.run(scrape(load_config(), args.only, args.headed))
    run = record(results, stats)
    for rid, s in run["retailers"].items():
        print(f"{rid:10} {s['status']:8} requests={s.get('requests', 0):3} raw={s.get('offers', 0):4} "
              f"tracked={s.get('tracked', 0):4} errors={len(s.get('errors', []))}")
    print(f"tracked listings: {run['tracked_listings']}  products: {run['products']}")


if __name__ == "__main__":
    main()
