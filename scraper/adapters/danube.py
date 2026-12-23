"""Danube: the product search behind danube.sa (Algolia).

Danube's index also carries purchases in the last 7 days, the one real
sales figure any of these retailers publishes; it feeds the best-seller
score.
"""
from __future__ import annotations

import json
import re
from urllib.parse import urlencode

from scraper.adapters.base import Adapter, RunStats
from scraper.models import Offer

SITE = "https://danube.sa"
PAGE_SIZE = 50
# Danube's public, search-only Algolia key, as published in its own pages
DEFAULTS = {"app_id": "1D2IEWLQAD", "api_key": "87ca3b6b2ce56f0bb76fc194a8d170e2",
            "index": "spree_products", "tenant_id": 1}
_BARCODE_IN_IMAGE = re.compile(r"/(\d{8,14})(?:_\d+)?\.(?:jpe?g|png|webp)$", re.I)


def parse_search(data: dict, source: str, offset: int = 0) -> tuple[list[Offer], int]:
    offers = []
    for i, h in enumerate(data.get("hits") or []):
        price = h.get("price")
        if not price or h.get("weighted"):
            continue
        orig = h.get("original_price")
        image = h.get("image") or None
        stores = h.get("inventory_modifiers") or {}
        bc = _BARCODE_IN_IMAGE.search(image or "")
        offers.append(Offer(
            retailer="danube",
            product_id=str(h.get("objectID") or h.get("master_id")),
            name=(h.get("full_name_en") or h.get("name_en") or "").strip(),
            price=float(price),
            was_price=float(orig) if orig and float(orig) > float(price) else None,
            url=SITE + (h.get("url_en") or ""),
            image=image,
            brand_raw=h.get("brand_en"),
            in_stock=bool(h.get("in_stock", True)),
            sales_7d=h.get("purchases_last_7_days"),
            stores_total=len(stores) or None,
            stores_in_stock=sum(1 for v in stores.values() if v.get("in_stock")) if stores else None,
            barcode=bc.group(1) if bc else None,
            source=source,
            rank=offset + i,
        ))
    return offers, int(data.get("nbPages") or 1)


class Danube(Adapter):
    id = "danube"

    def __init__(self, *a, **kw):
        super().__init__(*a, **kw)
        self.algolia = {k: self.cfg.get(k, v) for k, v in DEFAULTS.items()}

    async def collect(self, session, stats: RunStats) -> list[Offer]:
        a = self.algolia
        url = f"https://{a['app_id']}-dsn.algolia.net/1/indexes/{a['index']}/query"
        headers = {"X-Algolia-Application-Id": a["app_id"], "X-Algolia-API-Key": a["api_key"],
                   "Content-Type": "application/json"}
        out: list[Offer] = []
        for q in self.queries:
            source = f"search:{q}"
            for page in range(self.max_pages):
                params = urlencode({"query": q, "hitsPerPage": PAGE_SIZE, "page": page,
                                    "filters": f"tenant_id = {a['tenant_id']}"})
                try:
                    r = await session.api(url, "POST", json.dumps({"params": params}), headers)
                    found, pages = parse_search(self.loads(r.text), source, offset=page * PAGE_SIZE)
                except Exception as exc:  # noqa: BLE001
                    self.error(stats, source, exc)
                    break
                out += found
                self.note(stats, source, len(found))
                if page + 1 >= pages:
                    break
        return out
