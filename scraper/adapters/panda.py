"""Panda: server-rendered search result pages on panda.sa. The product
records (price, struck-through price, barcode, picture) come from the
data Next.js streams into the page."""
from __future__ import annotations

import re
from urllib.parse import quote

from scraper.adapters.base import Adapter, RunStats, json_array_after
from scraper.adapters.carrefour import flight_text
from scraper.models import Offer
from scraper.textparse import slug

SITE = "https://www.panda.sa"


def _num(v) -> float | None:
    try:
        return float(v) if v not in (None, "") else None
    except (TypeError, ValueError):
        return None


def parse_listing(html: str, source: str, offset: int = 0) -> tuple[list[Offer], int]:
    flight = flight_text(html)
    products = json_array_after(flight, "products") or []
    offers = []
    for i, p in enumerate(products):
        varieties = p.get("varieties") or []
        if not varieties:
            continue
        v = varieties[0]
        price = _num(v.get("price"))
        if not price:
            continue
        was = _num(v.get("undiscounted_price"))
        desc = str(v.get("availability_desc") or "").lower()
        name = re.sub(r"\s+", " ", p.get("name") or "").strip()
        offers.append(Offer(
            retailer="panda",
            product_id=str(v.get("id") or p.get("id")),
            name=name,
            price=price,
            was_price=was if was and was > price else None,
            url=f"{SITE}/en/p/{slug(name)}-{v.get('id')}",
            image=(v.get("imageURL") or "").split("?")[0] or None,
            brand_raw=(p.get("brand") or {}).get("name"),
            in_stock=v.get("availability") != 0 and "out of stock" not in desc,
            barcode=str(v["barcode"]) if v.get("barcode") else None,
            source=source,
            rank=offset + i,
            extra={"category": (p.get("category") or {}).get("name")},
        ))
    tp = re.search(r'"totalPages":(\d+)', flight)
    return offers, int(tp.group(1)) if tp else 1


class Panda(Adapter):
    id = "panda"

    async def collect(self, session, stats: RunStats) -> list[Offer]:
        out: list[Offer] = []
        for q in self.queries:
            source = f"search:{q}"
            seen = 0
            for page in range(1, self.max_pages + 1):
                url = f"/en/plp?search_key={quote(q)}" + (f"&page={page}" if page > 1 else "")
                try:
                    r = await session.fetch(url)
                    found, pages = parse_listing(r.text, source, offset=seen)
                except Exception as exc:  # noqa: BLE001
                    self.error(stats, source, exc)
                    break
                seen += len(found)
                out += found
                self.note(stats, source, len(found))
                if not found or page >= pages:
                    break
        return out
