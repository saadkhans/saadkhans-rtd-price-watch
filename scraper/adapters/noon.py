"""noon KSA: the catalog search API the noon website calls."""
from __future__ import annotations

from urllib.parse import quote

from scraper.adapters.base import Adapter, RunStats
from scraper.models import Offer

API = "/_vs/nc/mp-customer-catalog-api/api/v3/u/search/?q={q}&page={page}&limit=50"
SITE = "https://www.noon.com/saudi-en"
PAGE_SIZE = 50


def parse_search(data: dict, source: str, offset: int = 0) -> list[Offer]:
    offers = []
    for i, h in enumerate(data.get("hits") or []):
        sale = h.get("sale_price")
        base = h.get("price")
        price = sale if sale else base
        if not price:
            continue
        sku = h.get("sku_config") or h.get("sku") or h.get("catalog_sku")
        pdp = h.get("pdp_url") or f"/{h.get('url', '')}/{sku}/p/"
        rating = h.get("product_rating") or {}
        specs = h.get("plp_specifications") or {}
        offers.append(Offer(
            retailer="noon",
            product_id=str(sku),
            name=(h.get("name") or "").strip(),
            price=float(price),
            was_price=float(base) if sale and base and float(base) > float(sale) else None,
            url=SITE + (pdp if pdp.startswith("/") else "/" + pdp),
            image=h.get("image_url"),
            brand_raw=h.get("brand") or (h.get("brand_code") or "").replace("_", " ") or None,
            in_stock=bool(h.get("is_buyable", True)) and (h.get("stock") is None or h.get("stock", 0) > 0),
            seller=h.get("store_name"),
            rating=rating.get("value"),
            rating_count=rating.get("count"),
            is_bestseller=bool(h.get("is_bestseller")),
            ready_to_drink=("ready to drink" in str(specs.get("Form", "")).lower()
                            or str(specs.get("Formation", "")).lower() == "liquid"),
            source=source,
            rank=offset + i,
        ))
    return offers


class Noon(Adapter):
    id = "noon"

    async def collect(self, session, stats: RunStats) -> list[Offer]:
        out: list[Offer] = []
        for q in self.queries:
            source = f"search:{q}"
            for page in range(1, self.max_pages + 1):
                try:
                    r = await session.fetch(API.format(q=quote(q), page=page), headers={"x-locale": "en-sa"})
                    data = self.loads(r.text)
                    found = parse_search(data, source, offset=(page - 1) * PAGE_SIZE)
                except Exception as exc:  # noqa: BLE001 - logged, run continues
                    self.error(stats, source, exc)
                    break
                out += found
                self.note(stats, source, len(found))
                if len(found) < PAGE_SIZE or page >= int(data.get("nbPages") or 1):
                    break
        return out
