from scraper.pipeline import units_sold
from scraper.sales import listing_rates, product_sales, rank_segments


def test_units_sold_counts_falls_and_ignores_restocked_stores():
    before = {"V101": 50, "V103": 20, "V105": 5, "V110": 9}
    after = {"V101": 44, "V103": 20, "V105": 40, "V120": 7}       # V105 restocked, V120 new
    assert units_sold(before, after) == (6, 1, 3)


def row(pid, ts, hours, sold, restocked=0, compared=37):
    return {"ts": ts, "date": ts[:10], "retailer": "tamimi", "product_id": pid, "cluster_id": "x",
            "hours": hours, "sold": sold, "restocked_stores": restocked, "stores_compared": compared}


def test_rates_over_the_window_and_minimum_hours():
    rows = [row("a", "2026-12-24T03:00:00+00:00", 9, 90), row("a", "2026-12-24T18:00:00+00:00", 15, 150),
            row("b", "2026-12-24T03:00:00+00:00", 3, 30),                     # too little time
            row("c", "2026-12-01T03:00:00+00:00", 24, 500)]                   # outside 7 days
    r = listing_rates(rows, today="2026-12-25")
    assert r["tamimi:a"]["per_day"] == 240 and r["tamimi:a"]["hours"] == 24
    assert "tamimi:b" not in r and "tamimi:c" not in r


def test_ranking_by_value_inside_each_segment():
    rates = {"tamimi:1": {"per_day": 100, "hours": 24, "restock_share": 0.1},
             "tamimi:2": {"per_day": 40, "hours": 24, "restock_share": 0},
             "tamimi:3": {"per_day": 10, "hours": 24, "restock_share": 0}}
    def prod(pid, seg, price, pack=1, ml=250):
        group = [{"key": f"tamimi:{pid}", "price": price, "pack": pack, "unit_ml": ml}]
        return {"id": pid, "segment": seg, "sales": product_sales(group, rates)}
    ps = [prod("1", "energy", 5), prod("2", "energy", 30, pack=4), prod("3", "hydration", 8, ml=500)]
    assert ps[1]["sales"]["sar_per_day"] == 1200 and ps[1]["sales"]["litres_per_day"] == 40
    totals = rank_segments(ps)
    assert ps[1]["sales"]["rank"] == 1 and ps[0]["sales"]["rank"] == 2          # value beats units
    assert ps[1]["sales"]["share"] == round(1200 / 1700, 3)
    assert totals["energy"] == {"products": 2, "sar_per_day": 1700, "units_per_day": 140}
    assert product_sales([{"key": "nahdi:9", "price": 5}], rates) is None
