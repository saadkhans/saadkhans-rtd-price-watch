"""Parsers against responses captured from each retailer (trimmed)."""
import json
from pathlib import Path

from scraper.adapters.carrefour import parse_listing as carrefour_parse
from scraper.adapters.lulu import parse_listing as lulu_parse
from scraper.adapters.nahdi import parse_search as nahdi_parse
from scraper.adapters.noon import parse_search as noon_parse
from scraper.textparse import classify

FX = Path(__file__).parent / "fixtures"


def test_noon():
    offers = noon_parse(json.loads((FX / "noon_search.json").read_text()), "search:gatorade")
    assert len(offers) == 4
    first = offers[0]
    assert first.price == 51.13 and first.was_price == 63.36
    assert first.url.startswith("https://www.noon.com/saudi-en/gatorade-cool-blue-raspberry-12x495ml/")
    assert first.brand_raw == "gatorade" and first.seller == "noon Grocery"
    assert first.rating_count == 14 and first.rank == 0
    second = offers[1]
    assert second.price == 5.25 and second.was_price is None
    assert second.is_bestseller and second.ready_to_drink
    assert offers[2].in_stock is False
    # brand-less title is classified through noon's brand field
    assert classify(second.name, second.brand_raw) == "hydration"


def test_carrefour():
    html = (FX / "carrefour_category.html").read_text()
    offers, pages = carrefour_parse(html, "category:Sports drinks")
    assert pages == 1
    assert [o.product_id for o in offers] == ["646051", "766357", "670649", "646053"]  # grid order first
    lemon = offers[0]
    assert lemon.name == "Gatorade Sports Drink Lemon-Lime 495ml"
    assert lemon.price == 4.99 and lemon.was_price is None
    assert lemon.url == "https://www.carrefourksa.com/mafsau/en/sport-drinks/gatorade-lemon-lime-495ml/p/646051"
    assert lemon.image.endswith("646051_main.jpg")
    assert lemon.brand_raw == "food_gatorade"
    punch = offers[2]
    assert punch.price == 4.25 and punch.was_price == 4.99 and punch.in_stock is False
    assert offers[1].brand_raw is None


def test_nahdi():
    offers, pages = nahdi_parse(json.loads((FX / "nahdi_search.json").read_text()), "search:electrolyte")
    assert pages == 12 and len(offers) == 4
    beef = offers[0]
    assert beef.price == 161 and beef.was_price == 180
    assert beef.url == "https://www.nahdionline.com/en-sa/applied-nutrition-beef-xp-clear-protein-drink-mixed-berry-12-x-500-ml-cans/pdp/103881429"
    assert beef.ready_to_drink
    assert classify(beef.name) == "protein_water"
    assert classify(offers[1].name) is None          # 14 sticks of powder
    assert classify(offers[2].name) == "hydration"   # Pedialyte 200 ml
    assert classify(offers[3].name) is None          # electrolyte drops


def test_lulu():
    offers = lulu_parse((FX / "lulu_search.html").read_text(), "search:red bull")
    assert [o.product_id for o in offers] == ["21158-ea", "1990211", "1784823"]
    rb = offers[0]
    assert rb.name == "Red Bull Energy Drink 250 ml" and rb.price == 12.35 and rb.was_price is None
    assert rb.url == "https://gcc.luluhypermarket.com/en-sa/red-bull-energy-drink-250-ml/p/21158-ea/"
    assert "c8ef2c26" in rb.image            # main picture, not the hover one
    white = offers[1]
    assert white.price == 39.95 and white.was_price == 49.40
    assert classify(white.name) == "energy"
    assert classify(offers[2].name) is None


def test_danube():
    from scraper.adapters.danube import parse_search
    offers, pages = parse_search(json.loads((FX / "danube_search.json").read_text()), "search:gatorade")
    assert pages == 1 and len(offers) == 3
    bar, mixed, lemon = offers
    assert classify(bar.name) is None                       # protein bar, 80 g
    assert mixed.name == "Gatorade Sports Drink Mixed Fruit Flavoured 495ml"
    assert mixed.price == 5.25 and mixed.was_price == 6
    assert mixed.url == "https://danube.sa/en/products/gatorade-sports-drink-mixed-fruit-flavoured-495ml"
    assert mixed.sales_7d == 37 and mixed.barcode == "012000055799"
    assert classify(mixed.name, mixed.brand_raw) == "hydration"
    assert lemon.in_stock is False and lemon.barcode == "012000055782"


def test_tamimi():
    from scraper.adapters.tamimi import parse_search
    offers, pages = parse_search(json.loads((FX / "tamimi_search.json").read_text()), "search:energy drink", "V152")
    assert pages == 1 and len(offers) == 4
    code_red, loco, p2o, green = offers
    assert code_red.name == "Code Red Energy Drink Zero 240ml" and code_red.price == 5.5 and code_red.was_price is None
    assert loco.price == 8.5 and loco.was_price == 9.95
    assert loco.url == "https://www.tamimimarkets.com/products/mango-loco-energy-drink-430274"
    assert loco.barcode == "5061013945684"
    assert classify(p2o.name, p2o.brand_raw) == "protein_water"     # Protein2O hydration drink
    assert green.in_stock is False
    assert classify(green.name, green.brand_raw) == "energy"


def test_panda():
    from scraper.adapters.panda import parse_listing
    offers, pages = parse_listing((FX / "panda_search.html").read_text(), "search:power horse")
    assert pages == 2 and len(offers) == 3
    single, four, gator = offers
    assert single.url == "https://www.panda.sa/en/p/power-horse-red-rush-250ml-158464"
    assert single.price == 9.25 and single.was_price is None and single.in_stock
    assert four.price == 32.5 and four.was_price == 36.0
    assert gator.name == "Gatorade Lemon Lime 495ml" and gator.in_stock is False
    assert gator.barcode == "0120000557820"
    assert classify(four.name, four.brand_raw) == "energy"


# ---------- stock by store

def test_danube_counts_stores_in_stock():
    from scraper.adapters.danube import parse_search
    offers, pages = parse_search(json.loads((FX / "danube_stock.json").read_text()), "search:red bull")
    o = offers[0]
    assert (o.stores_total, o.stores_in_stock) == (10, 8)
    assert o.units is None


def test_tamimi_units_at_every_store():
    from scraper.adapters.tamimi import parse_search
    offers, _ = parse_search(json.loads((FX / "tamimi_stock.json").read_text()), "search:red bull", "V152")
    classic, vanilla = offers
    assert classic.price == 12 and classic.in_stock
    assert classic.stores_total == 38 and classic.stores_in_stock == 38
    assert classic.store_units["V110"] == 2410
    assert vanilla.stores_in_stock == 35 and vanilla.store_units["V115"] == 0
    assert vanilla.units == sum(vanilla.store_units.values())


def test_tamimi_duplicate_store_codes_count_once():
    from scraper.adapters.tamimi import _set_stock, drop_mirror_stores
    from scraper.models import Offer
    offers = []
    for i in range(25):
        o = Offer(retailer="tamimi", product_id=str(i), name=f"Drink {i}", price=5.0, url="")
        _set_stock(o, {"V101": i * 3, "V108": i * 3, "V110": i * 7 + 1, "V120": 40 - i})
        offers.append(o)
    assert drop_mirror_stores(offers) == ["V108"]
    assert offers[5].stores_total == 3 and offers[5].units == 15 + 36 + 35
    assert drop_mirror_stores(offers[:5]) == []     # too few items to tell


def test_tamimi_near_identical_store_codes_count_once():
    from scraper.adapters.tamimi import _set_stock, drop_mirror_stores
    from scraper.models import Offer
    offers = []
    for i in range(40):
        o = Offer(retailer="tamimi", product_id=str(i), name=f"Drink {i}", price=5.0, url="")
        # V555 copies V511 except on one item (read a moment later); V101 and V108 often agree but not mostly
        _set_stock(o, {"V511": i * 5, "V555": i * 5 + (1 if i == 7 else 0),
                       "V101": i * 2, "V108": i * 2 if i % 3 else i + 100})
        offers.append(o)
    assert drop_mirror_stores(offers) == ["V555"]
    assert offers[3].stores_total == 3
