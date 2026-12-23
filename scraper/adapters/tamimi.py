"""Tamimi Markets: the product search behind tamimimarkets.com
(Constructor.io). Prices and stock are per store; the default store is the
one the website shows a guest."""
from __future__ import annotations

import math
from urllib.parse import quote

from scraper.adapters.base import Adapter, RunStats
from scraper.models import Offer

PAGE_SIZE = 50
# Tamimi's public search key, as published in its own pages
DEFAULTS = {"api_key": "key_87HUpZO6lbVJRtwV", "store": "V152"}


def search_url(q: str, page: int, key: str, store: str) -> str:
    hidden = "&".join(f"fmt_options%5Bhidden_fields%5D={f}.{store}"
                      for f in ("price", "net_price", "discount", "on_promotion", "in_stock", "stock"))
    return (f"https://ac.cnstrc.com/search/{quote(q)}?key={key}&section=Products&page={page}"
            f"&num_results_per_page={PAGE_SIZE}&us={store}&{hidden}")


def parse_search(data: dict, source: str, store: str, offset: int = 0) -> tuple[list[Offer], int]:
    res = data.get("response") or {}
    offers = []
    for i, r in enumerate(res.get("results") or []):
        d = r.get("data") or {}
        base = (d.get("price") or {}).get(store)
        now = (d.get("net_price") or {}).get(store) or base
        if not now:
            continue
        brand = (d.get("brand") or "").strip()
        name = " ".join(x for x in (brand, (r.get("value") or "").strip(), (d.get("variant") or "").strip()) if x)
        offers.append(Offer(
            retailer="tamimi",
            product_id=str(d.get("variation_id") or d.get("id")),
            name=name,
            price=float(now),
            was_price=float(base) if base and float(base) > float(now) else None,
            url=d.get("url") or "",
            image=d.get("image_url"),
            brand_raw=brand or None,
            in_stock=bool((d.get("in_stock") or {}).get(store, True)),
            barcode=str(d["barcode"]) if d.get("barcode") else None,
            source=source,
            rank=offset + i,
        ))
    pages = max(1, math.ceil((res.get("total_num_results") or 0) / PAGE_SIZE))
    return offers, pages


class Tamimi(Adapter):
    id = "tamimi"

    def __init__(self, *a, **kw):
        super().__init__(*a, **kw)
        self.key = self.cfg.get("api_key", DEFAULTS["api_key"])
        self.store = self.cfg.get("store", DEFAULTS["store"])

    async def collect(self, session, stats: RunStats) -> list[Offer]:
        out: list[Offer] = []
        for q in self.queries:
            source = f"search:{q}"
            for page in range(1, self.max_pages + 1):
                try:
                    r = await session.api(search_url(q, page, self.key, self.store))
                    found, pages = parse_search(self.loads(r.text), source, self.store,
                                                offset=(page - 1) * PAGE_SIZE)
                except Exception as exc:  # noqa: BLE001
                    self.error(stats, source, exc)
                    break
                out += found
                self.note(stats, source, len(found))
                if page >= pages:
                    break
        return out
