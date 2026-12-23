"""End to end on fixtures: offers -> records -> site data, in a temp folder."""
import json
from pathlib import Path

import pytest

import scraper.build_site as build_site
import scraper.pipeline as pipeline
import scraper.run as run
from scraper.adapters.base import RunStats
from scraper.adapters.carrefour import parse_listing as carrefour_parse
from scraper.adapters.lulu import parse_listing as lulu_parse
from scraper.adapters.nahdi import parse_search as nahdi_parse
from scraper.adapters.noon import parse_search as noon_parse
from scraper.models import Offer

FX = Path(__file__).parent / "fixtures"


@pytest.fixture
def tmp_data(tmp_path, monkeypatch):
    monkeypatch.setattr(pipeline, "DATA", tmp_path / "data")
    monkeypatch.setattr(run, "DATA", tmp_path / "data")
    monkeypatch.setattr(build_site, "DATA", tmp_path / "data")
    monkeypatch.setattr(build_site, "DOCS", tmp_path / "docs")
    monkeypatch.setattr(pipeline.Catalog.__init__, "__defaults__", (tmp_path / "data" / "catalog.json",))
    return tmp_path


def fixture_results():
    noon = noon_parse(json.loads((FX / "noon_search.json").read_text()), "search:gatorade")
    car, _ = carrefour_parse((FX / "carrefour_category.html").read_text(), "category:Sports drinks")
    nahdi, _ = nahdi_parse(json.loads((FX / "nahdi_search.json").read_text()), "search:electrolyte")
    lulu = lulu_parse((FX / "lulu_search.html").read_text(), "search:red bull")
    # LuLu also lists Lemon-Lime, so the same drink appears at two retailers
    lulu.append(Offer(retailer="lulu", product_id="1675296", name="Gatorade Sports Drink Lemon-Lime 495 ml",
                      price=6.20, url="https://gcc.luluhypermarket.com/en-sa/x/p/1675296/", source="search:gatorade"))
    return {"noon": noon, "carrefour": car, "nahdi": nahdi, "lulu": lulu}


def test_record_and_build(tmp_data):
    stats = {rid: RunStats() for rid in ("noon", "carrefour", "nahdi", "lulu")}
    out = run.record(fixture_results(), stats)
    assert out["retailers"]["nahdi"]["tracked"] == 2          # sticks and drops dropped
    site = build_site.build()
    by_title = {p["title"]: p for p in site["products"]}

    lemon = next(p for p in site["products"] if p["title"].startswith("Gatorade Sports Drink Lemon-Lime"))
    assert lemon["retailer_count"] == 2
    assert lemon["best"]["retailer"] == "carrefour" and lemon["best"]["price"] == 4.99
    assert lemon["spread"] == pytest.approx(1.21)
    assert [o["retailer"] for o in lemon["offers"]] == ["carrefour", "lulu"]

    # out-of-stock listing is listed last and not the best price
    punch = next(p for p in site["products"] if p["title"] == "Gatorade Sports Drink Fruit Punch 495ml")
    assert punch["best"]["in_stock"] is False

    segs = {s["id"]: s["count"] for s in site["segments"]}
    assert segs["hydration"] >= 5 and segs["energy"] == 2 and segs["protein_water"] == 1
    assert all(p["rank"] >= 1 for p in site["products"])
    assert (tmp_data / "docs" / "latest.csv").exists()
    assert (tmp_data / "data" / "history").glob("*.csv")


def test_ids_are_stable_and_blocked_retailer_is_carried_over(tmp_data):
    stats = {rid: RunStats() for rid in ("noon", "carrefour", "nahdi", "lulu")}
    run.record(fixture_results(), stats)
    first = {o["key"]: o["cluster_id"] for o in json.loads((tmp_data / "data" / "latest_offers.json").read_text())}

    # second run: Carrefour blocked
    results = fixture_results()
    results["carrefour"] = []
    stats = {rid: RunStats() for rid in ("noon", "carrefour", "nahdi", "lulu")}
    stats["carrefour"].status = "blocked"
    run.record(results, stats)
    second = json.loads((tmp_data / "data" / "latest_offers.json").read_text())
    assert {o["key"]: o["cluster_id"] for o in second} == first
    assert all(o.get("stale") for o in second if o["retailer"] == "carrefour")
    assert any(o["retailer"] == "carrefour" for o in second)


def test_barcode_links_listings_with_different_titles(tmp_data):
    cat = pipeline.Catalog()
    base = dict(brand="Gatorade", segment="hydration", unit_ml=495.0, pack=1, variant=[], title="x")
    a = dict(base, key="danube:1", retailer="danube", barcode="012000055782", variant=["lemonlime"])
    b = dict(base, key="panda:2", retailer="panda", barcode="12000055782")          # no flavour in its title
    c = dict(base, key="panda:3", retailer="panda", barcode="12000055782", pack=12)  # 12-pack, same barcode
    ca, cb, cc = (cat.assign(o, "2026-12-23") for o in (a, b, c))
    assert ca == cb
    assert cc != ca


def test_listing_moves_when_its_pack_is_read_differently(tmp_data):
    cat = pipeline.Catalog()
    o = dict(key="danube:9", retailer="danube", brand="Red Bull", segment="energy", unit_ml=250.0,
             pack=1, variant=[], title="Red Bull Energy Drink 24*250ml")
    first = cat.assign(o, "2026-12-23")
    second = cat.assign(dict(o, pack=24), "2026-12-24")
    assert first != second and cat.data["clusters"][second]["pack"] == 24
