from __future__ import annotations

from dataclasses import asdict, dataclass, field


@dataclass
class Offer:
    """One product as one retailer lists it, at one moment."""

    retailer: str               # adapter id, e.g. "noon"
    product_id: str             # the retailer's own id or SKU
    name: str
    price: float                # what a shopper pays now (SAR, VAT incl.)
    url: str
    was_price: float | None = None   # struck-through price, if on offer
    image: str | None = None
    brand_raw: str | None = None     # brand as the retailer labels it
    in_stock: bool = True
    seller: str | None = None        # marketplace seller (noon)
    rating: float | None = None
    rating_count: int | None = None
    is_bestseller: bool = False      # retailer's own best-seller badge
    ready_to_drink: bool = False     # retailer says "ready to drink"
    sales_7d: int | None = None      # units sold in the last 7 days, where the retailer shows it
    barcode: str | None = None       # EAN/UPC, where the retailer shows it
    source: str = ""                 # query or category that found it
    rank: int = 0                    # position in that result list (0 = top)
    currency: str = "SAR"
    extra: dict = field(default_factory=dict)

    @property
    def key(self) -> str:
        return f"{self.retailer}:{self.product_id}"

    def to_dict(self) -> dict:
        d = asdict(self)
        d["key"] = self.key
        return d
