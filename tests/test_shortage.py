from scraper.shortage import assess, listing_series, sell_down


def rows(retailer, pid, readings):
    return [{"ts": ts, "date": ts[:10], "retailer": retailer, "product_id": pid, "cluster_id": "p1",
             "stores_total": t, "stores_in_stock": i, "units": u} for ts, t, i, u in readings]


def offer(retailer, pid, total, instock, units=None):
    return {"key": f"{retailer}:{pid}", "retailer": retailer, "stores_total": total,
            "stores_in_stock": instock, "units": units}


def test_sell_down_ignores_restocks_and_needs_ten_hours():
    s = listing_series(rows("tamimi", "1", [
        ("2026-12-20T03:00:00+00:00", 38, 38, 1000),
        ("2026-12-20T18:00:00+00:00", 38, 37, 900),
        ("2026-12-21T03:00:00+00:00", 38, 36, 820),
        ("2026-12-21T18:00:00+00:00", 38, 38, 1500),   # restock
        ("2026-12-22T03:00:00+00:00", 38, 38, 1420),
    ]))["tamimi:1"]
    per_day, restocked = sell_down(s)
    assert restocked
    assert per_day == (100 + 80 + 80) / 2.0
    assert sell_down(s[:1]) == (None, False)
    assert sell_down(s[:2])[0] is not None                      # 15 hours apart
    short = listing_series(rows("tamimi", "1", [("2026-12-20T03:00:00+00:00", 38, 38, 1000),
                                                 ("2026-12-20T08:00:00+00:00", 38, 38, 990)]))["tamimi:1"]
    assert sell_down(short) == (None, False)                    # only 5 hours apart


def test_short_and_falling_products():
    # Danube: 19 of 82 stores have it -> short
    st = assess([offer("danube", "a", 82, 19)], {})
    assert st["status"] == "short" and st["availability"] == round(19 / 82, 3)
    assert st["reasons"][0] == "In stock at 19 of 82 Danube stores"

    # Tamimi: units falling 200/day with 1,000 left -> about 5 days -> falling
    series = listing_series(rows("tamimi", "b", [
        ("2026-12-21T03:00:00+00:00", 38, 36, 1400),
        ("2026-12-22T03:00:00+00:00", 38, 34, 1200),
        ("2026-12-23T03:00:00+00:00", 38, 33, 1000),
    ]))
    st = assess([offer("tamimi", "b", 38, 33, 1000)], series, today="2026-12-23")
    assert st["status"] == "falling"
    assert st["per_day"] == 200 and st["days_left"] == 5
    assert any("roughly 5 days left" in r for r in st["reasons"])

    # a store-by-store sales rate, where there is one, wins over the total
    st = assess([offer("tamimi", "b", 38, 33, 1000)], series, today="2026-12-23",
                rates={"tamimi:b": {"per_day": 50, "hours": 48, "restock_share": 0.2}})
    assert st["per_day"] == 50 and st["days_left"] == 20 and st["status"] == "ok"
    assert "Some Tamimi stores restocked in the last week" in st["reasons"]


def test_availability_drop_over_a_week():
    series = listing_series(rows("danube", "c", [
        ("2026-12-14T03:00:00+00:00", 90, 85, None),
        ("2026-12-23T03:00:00+00:00", 90, 60, None),
    ]))
    st = assess([offer("danube", "c", 90, 60)], series, today="2026-12-23")
    assert abs(st["change_7d"] - (60 / 90 - 85 / 90)) < 0.002
    assert st["status"] == "falling"
    assert "Availability down from 94% of stores a week ago" in st["reasons"]


def test_out_everywhere_and_untracked():
    assert assess([offer("danube", "d", 80, 0)], {})["status"] == "out"
    assert assess([{"key": "nahdi:1", "retailer": "nahdi"}], {}) is None
