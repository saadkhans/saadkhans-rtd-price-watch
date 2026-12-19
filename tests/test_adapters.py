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
