"""LuLu KSA: server-rendered search result pages (Akinon storefront)."""
from __future__ import annotations

import re
from urllib.parse import quote

from parsel import Selector
from price_parser import Price

from scraper.adapters.base import Adapter, RunStats
from scraper.models import Offer

SITE = "https://gcc.luluhypermarket.com"
PAGE_SIZE = 20


def _amount(text: str | None) -> float | None:
    if not text:
        return None
    p = Price.fromstring(text.strip())
    return float(p.amount) if p.amount is not None else None


def parse_listing(html: str, source: str, offset: int = 0) -> list[Offer]:
    sel = Selector(text=html)
    offers = []
    for i, card in enumerate(sel.css(".app-product-card")):
        link = card.css(".app-card-name a")
        name = " ".join(link.css("::text").getall()).strip()
        href = link.attrib.get("href", "")
        if not name or not href:
            continue
        now, was = None, None
        for node in card.css('[data-testid="product-price"]'):
            value = _amount("".join(node.css("::text").getall()))
            if value is None:
                continue
            if "line-through" in node.attrib.get("class", ""):
                was = value
            elif now is None:
                now = value
        if now is None:
            continue
        pid = re.search(r"/p/([\w-]+)", href)
        imgs = card.css("img")
        main = next((im for im in imgs if "hover" not in im.attrib.get("alt", "").lower()), imgs[0] if imgs else None)
        image = None
        if main is not None:
            srcset = main.attrib.get("srcset", "")
            image = srcset.split(",")[-1].strip().split(" ")[0] if srcset else main.attrib.get("src")
        text = " ".join(card.css("::text").getall()).lower()
        offers.append(Offer(
            retailer="lulu",
            product_id=pid.group(1) if pid else href,
            name=name,
            price=now,
            was_price=was if was and was > now else None,
            url=SITE + href.split("?")[0],
            image=image or None,
            in_stock="out of stock" not in text,
            source=source,
            rank=offset + i,
        ))
    return offers


class Lulu(Adapter):
    id = "lulu"

    async def collect(self, session, stats: RunStats) -> list[Offer]:
        out: list[Offer] = []
        for q in self.queries:
            source = f"search:{q}"
            for page in range(1, self.max_pages + 1):
                url = f"/en-sa/list/?search_text={quote(q)}" + (f"&page={page}" if page > 1 else "")
                try:
                    r = await session.fetch(url)
                    found = parse_listing(r.text, source, offset=(page - 1) * PAGE_SIZE)
                except Exception as exc:  # noqa: BLE001
                    self.error(stats, source, exc)
                    break
                out += found
                self.note(stats, source, len(found))
                if len(found) < PAGE_SIZE:
                    break
        return out
