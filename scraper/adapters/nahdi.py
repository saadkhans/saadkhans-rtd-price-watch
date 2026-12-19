"""Nahdi: the product search the Nahdi website calls (Algolia, behind
Nahdi's own proxy)."""
from __future__ import annotations

import json
import re
from urllib.parse import quote

from scraper.adapters.base import Adapter, RunStats
from scraper.models import Offer

SITE = "https://www.nahdionline.com/en-sa"
DEFAULT_PATH = "search/comp1756901173791___prod_en_products"
PAGE_SIZE = 40
# Nahdi's own product class; these are powders, gels and supplements
NOT_RTD_CLASSES = ("WHEY", "POWDER", "PRE WORKOUT", "GAINER", "CREATINE", "AMINO", "BCAA", "VITAMIN")


def _num(text) -> float | None:
    if text is None:
        return None
    m = re.search(r"\d+(?:[.,]\d+)?", str(text).replace(",", ""))
    return float(m.group(0)) if m else None


def parse_search(data: dict, source: str, offset: int = 0) -> tuple[list[Offer], int]:
    """Return (drinks on this page, number of result pages). Powders and
    supplements are skipped here, so paging must not rely on len(offers)."""
    res = (data.get("results") or [data])[0]
    offers = []
    for i, h in enumerate(res.get("hits") or []):
        sar = ((h.get("price") or {}).get("SAR") or {})
        price = _num(sar.get("default"))
        cls = str(h.get("imf_class") or "").upper()
        if not price or any(c in cls for c in NOT_RTD_CLASSES):
            continue
        was = _num(sar.get("default_original_formated"))
        slug = (h.get("url") or "").rstrip("/").split("/")[-1]
        sku = str(h.get("sku") or h.get("objectID"))
        rating = h.get("rating")
        offers.append(Offer(
            retailer="nahdi",
            product_id=sku,
            name=(h.get("name") or "").strip(),
            price=price,
            was_price=was if was and was > price else None,
            url=f"{SITE}/{slug}/pdp/{sku}" if slug else f"{SITE}/search?query={quote(h.get('name', ''))}",
            image=(h.get("image_url") or "").split("?")[0] or None,
            rating=float(rating) if isinstance(rating, (int, float)) else None,
            ready_to_drink="rtd" in str(h.get("imf_class") or "").lower(),
            source=source,
            rank=offset + i,
            extra={"class": h.get("imf_class"), "fulfilment": h.get("fulfilment_source")},
        ))
    return offers, int(res.get("nbPages") or 1)


class Nahdi(Adapter):
    id = "nahdi"

    def __init__(self, *a, **kw):
        super().__init__(*a, **kw)
        self.search_path = self.cfg.get("search_path", DEFAULT_PATH)

    def _body(self, q: str, page: int) -> str:
        return json.dumps({
            "params": {"page": page, "query": q, "hitsPerPage": PAGE_SIZE,
                       "ruleContexts": ["search"], "facetFilters": []},
            "spa": {"device": {"id": "rtd-price-watch", "platform": "web"},
                    "session-id": "rtd-price-watch", "zone_ids": ""},
        })

    async def _search(self, session, q: str, page: int):
        url = f"/api/proxy/b12?path={quote(self.search_path, safe='')}&locale=en-SA"
        return await session.fetch(url, method="POST", body=self._body(q, page),
                                   headers={"Content-Type": "application/json"})

    async def _rediscover(self, session, stats: RunStats) -> bool:
        """The search path carries a deploy id. If it stops working, open the
        search page once and read the new path from the requests it makes."""
        urls = await session.resource_urls(f"{SITE}/search?query=protein", "/api/proxy/b12?path=search")
        for u in urls:
            m = re.search(r"path=([^&]+)", u)
            if m:
                from urllib.parse import unquote
                self.search_path = unquote(m.group(1))
                stats.errors.append(f"search path rediscovered: {self.search_path}")
                await session.page.goto(self.origin, wait_until="domcontentloaded")
                return True
        return False

    async def collect(self, session, stats: RunStats) -> list[Offer]:
        out: list[Offer] = []
        rediscovered = False
        for q in self.queries:
            source = f"search:{q}"
            for page in range(self.max_pages):
                try:
                    r = await self._search(session, q, page)
                    if r.status != 200 and not rediscovered:
                        rediscovered = True
                        if await self._rediscover(session, stats):
                            r = await self._search(session, q, page)
                    found, pages = parse_search(self.loads(r.text), source, offset=page * PAGE_SIZE)
                except Exception as exc:  # noqa: BLE001
                    self.error(stats, source, exc)
                    break
                out += found
                self.note(stats, source, len(found))
                if page + 1 >= pages:
                    break
        return out
