"""Real titles seen on Carrefour KSA, noon, Nahdi and LuLu (Dec 2026)."""
import pytest

from scraper.textparse import brand_name, classify, parse_size, variant_key


@pytest.mark.parametrize("title,ml,pack", [
    ("Gatorade Sports Drink Lemon-Lime 495ml", 495, 1),
    ("Red Bull Energy Drink 250ml x 4", 250, 4),
    ("Applied Nutrition Beef Xp Clear Protein Drink, Mixed Berry (12 x 500 ml Cans)", 500, 12),
    ("Sting Energy Drink Berry Flavour Can 185ml x 30", 185, 30),
    ("Red Bull Winter Edition Iced Vanilla Berry Energy Drink – 4 × 250 ml", 250, 4),
    ("Aquafina Still Drinking Water Bottle 6 x 1.5 Litres", 1500, 6),
    ("Nada Power Milk Vanilla & Mixed Fruits Flavored 40g Protein Milk Drink 425ml", 425, 1),
    ("Musashi High Protein Drink - Vanilla (375ml × 6)", 375, 6),
    ("Vitalix Lean Mass Protein Mango 500 Ml X 12 Pcs", 500, 12),
    ("Monster Energy Drink Green 500ml x 12", 500, 12),
    ("Ready Clear Protein Water - Pink Grapefruit, 16.9 fl oz Bottles (12-Pack)", 499.8, 12),
    ("Applied Nutrition Sparkling Protein Water ... 330ml – 10g Protein, Dairy & Gluten Free pack of 12", 330, 12),
    ("Pedialyte Electrolyte Water with Zero Sugar 1 Liter, 4 Pack", 1000, 4),
    ("Grenade 20g Protein Dark Chocolate Raspberry Flavour Protein Bar 60 g", None, 1),
])
def test_parse_size(title, ml, pack):
    got_ml, got_pack = parse_size(title)
    assert got_pack == pack
    if ml is None:
        assert got_ml is None
    else:
        assert got_ml == pytest.approx(ml, rel=0.01)


@pytest.mark.parametrize("title,segment", [
    ("Gatorade Sports Drink Lemon-Lime 495ml", "hydration"),
    ("Gatorade Orange 495ml", "hydration"),
    ("Red Bull Sugar Free Energy Drink 250ml", "energy"),
    ("Code Red Regular 240ml", "energy"),
    ("Power Horse Red Rush 250 ml", "energy"),
    ("Nada Vanilla Protein Milk 320ml", "protein_shake"),
    ("Almarai Muscle High Protein Chocolate Milk – 40g Protein, Lactose-Free, Sugar-Free – 400ml", "protein_shake"),
    ("QNT Life 25g Protein Shake Belgian Chocolate Flavour 330ml", "protein_shake"),
    ("Sparkling Protein Water, Apple Burst, 10g Protein, Enriched with Vitamin C & Coconut Water – 330 ml", "protein_water"),
    ("Applied Nutrition Beef Xp Clear Protein Drink, Mixed Berry (12 x 500 ml Cans)", "protein_water"),
    ("Protein2o 15g Whey Protein Isolate Drink Grape Flavor, 500ml", "protein_water"),
    ("Aquatein PRO Protein Water Mango 500ml", "protein_water"),
    ("Pedialyte Electrolyte Water with Zero Sugar 1 Liter, 4 Pack", "hydration"),
    ("Prime Hydration Drink Ice Pop 500ml", "hydration"),
    ("Prime Energy Drink Blue Raspberry 330ml", "energy"),
    # not tracked
    ("Grenade 20g Protein Dark Chocolate Raspberry Flavour Protein Bar 60 g", None),
    ("Applied Nutrition Clear Whey Isolate Powder 875g 35 Servings", None),
    ("Aquafina Still Drinking Water Bottle 6 x 1.5 Litres", None),
    ("Stainless Steel Sports Water Bottle 750ml Insulated", None),
    ("Nestle Full Cream Sweetened Condensed Milk 370 g", None),
    ("Almarai Full Fat Fresh Milk 1L", None),
    ("Precision Hydration Lite Electrolyte Effervescent Tablets 1 Tube", None),
])
def test_classify(title, segment):
    assert classify(title) == segment


def test_ready_to_drink_flag_rescues_missing_volume():
    title = "Sparkling Protein Water With Vitamin C Tropical Burst 1 Piece Ready To Drink Protein Beverage"
    assert classify(title) is None
    assert classify(title, ready_to_drink=True) == "protein_water"


@pytest.mark.parametrize("title,brand", [
    ("Gatorade Sports Drink Lemon-Lime 495ml", "Gatorade"),
    ("Almarai Protein Milk Chocolate 400ml", "Almarai"),
    ("Monster Energy Drink Mango 500ml", "Monster"),
    ("Nada 30g Protein Chocolate Milk 320 ml", "Nada"),
    ("Sparkling Protein Water Apple Burst 330 ml", "Sparkling"),
])
def test_brand(title, brand):
    assert brand_name(title) == brand


def test_brand_from_retailer_field():
    assert brand_name("Sparkling Protein Water Apple Burst 330 ml", "Applied Nutrition") == "Applied Nutrition"
    assert brand_name("Protein Milk Chocolate 400ml", "food_almarai") == "Almarai"


def test_variant_key_matches_across_retailers():
    carrefour = "Nada Chocolate Protein Milk 320ml"
    lulu = "Nada 30g Protein Chocolate Milk 320 ml"
    assert variant_key(carrefour) == variant_key(lulu) == ("chocolate",)
    assert variant_key("Gatorade Sports Drink Lemon-Lime 495ml") == variant_key("Gatorade Lemon Lime 495 ml")
    assert variant_key("Red Bull Energy Drink 250ml") == ()
    assert variant_key("Red Bull Sugar Free Energy Drink 250ml") == ("sugarfree",)
    assert variant_key("Gatorade Zero Lemon-Lime 495ml") != variant_key("Gatorade Lemon-Lime 495ml")
    assert variant_key("Almarai Protein Milk Chocolate 400ml 34g Protein Fat Free No Added Sugar") == ("chocolate",)
