"""Carrefour KSA: server-rendered category and search pages.

The product cards are rendered from a JSON payload that Next.js streams
into the page (self.__next_f). We decode that payload and read each
product's own record, which is far more reliable than scraping the card
markup.
"""
from __future__ import annotations

import json
import re
from urllib.parse import quote

from scraper.adapters.base import Adapter, RunStats
from scraper.models import Offer

SITE = "https://www.carrefourksa.com"
_PUSH = re.compile(r'self\.__next_f\.push\(\[1,"((?:[^"\\]|\\.)*)"\]\)')
_PID = re.compile(r'"productId":"(\d+)","productName":"')
_GRID = re.compile(r'href="/mafsau/en/[^"]+?/p/(\d+)')
_DECODER = json.JSONDecoder()


def flight_text(html: str) -> str:
    parts = []
    for raw in _PUSH.findall(html):
        try:
            parts.append(json.loads(f'"{raw}"'))
        except json.JSONDecodeError:
            continue
    return "".join(parts)


def _record_at(flight: str, pos: int) -> tuple[dict | None, int]:
    """Decode the JSON object that holds the productId found at `pos`."""
    start = flight.rfind('"additionalAttributes":{', 0, pos)
    if start < 0 or pos - start > 4000:
        return None, pos
    brace = start + len('"additionalAttributes":')
    try:
        obj, end = _DECODER.raw_decode(flight, brace)
    except json.JSONDecodeError:
        return None, pos
    return obj, end


def parse_listing(html: str, source: str) -> tuple[list[Offer], int]:
    """Return (offers in page order, total pages)."""
    flight = flight_text(html)
    records: dict[str, dict] = {}
    for m in _PID.finditer(flight):
        pid = m.group(1)
        if pid in records:
            continue
        obj, end = _record_at(flight, m.start())
        if not obj or obj.get("productId") != pid:
            continue
        bm = re.search(r'"brandName":"([^"]*)"', flight[end:end + 400])
        obj["_brand"] = bm.group(1) if bm else None
        records[pid] = obj

    grid = [p for p in dict.fromkeys(_GRID.findall(html)) if p in records]
    order = grid + [p for p in records if p not in grid]
    offers = []
    for rank, pid in enumerate(p for p in order if p in records):
        r = records[pid]
        price = r.get("sellingPrice")
        if price is None:
            continue
        marked = r.get("markedPrice")
        stock = (r.get("stock") or {}).get("stockLevelStatus", "inStock")
        offers.append(Offer(
            retailer="carrefour",
            product_id=pid,
            name=r.get("productName", "").strip(),
            price=float(price),
            was_price=float(marked) if marked and float(marked) > float(price) else None,
            url=SITE + (r.get("productUrl") or f"/mafsau/en/p/{pid}"),
            image=(r.get("imageUrl") or "").split("?")[0] or None,
            brand_raw=r.get("_brand"),
            in_stock=stock != "outOfStock",
            seller=r.get("shopName"),
            source=source,
            rank=rank,
        ))
    tp = re.search(r'"totalPages":(\d+)', flight)
    return offers, int(tp.group(1)) if tp else 1


class Carrefour(Adapter):
    id = "carrefour"

    def sources(self):
        for c in self.cfg.get("categories", []):
            yield f"category:{c.get('label', c['id'])}", f"/mafsau/en/c/{c['id']}?currentPage={{page}}"
        for q in self.queries:
            yield f"search:{q}", f"/mafsau/en/search?keyword={quote(q)}&currentPage={{page}}"

    async def collect(self, session, stats: RunStats) -> list[Offer]:
        out: list[Offer] = []
        for source, tmpl in self.sources():
            seen = 0
            for page in range(self.max_pages):
                try:
                    r = await session.fetch(tmpl.format(page=page))
                    found, pages = parse_listing(r.text, source)
                except Exception as exc:  # noqa: BLE001
                    self.error(stats, source, exc)
                    break
                for o in found:
                    o.rank += seen
                seen += len(found)
                out += found
                self.note(stats, source, len(found))
                if not found or page + 1 >= pages:
                    break
        return out
