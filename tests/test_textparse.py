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
    title = "Sparkling Protein Water With Vitamin C Tropical Burst, Coconut Water Powder, Dairy Free"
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


@pytest.mark.parametrize("title,brand,rtd,segment", [
    # live noon titles, 19 Dec 2026
    ("Protein2O 15G Whey Protein Isolate Infused Water, Ready To Drink, Gluten Free, Lactose Free, Flavor Fusion Variety Pack, 16.9 Oz Bottle (Pack Of 12)", "Health & Household", False, "protein_water"),
    ("Bucked Up Lightly Carbonated Protein Soda - 25g Whey Isolate - RTD - Zero Sugar, Sparkling Protein Soda - 473 ml flavored (Berry Blast)", "bucked_up", False, "protein_water"),
    ("Performance Protein Shake, Cocoa Pebbles, 30g of Protein, Ready to Drink, On-the-Go Snack, 11.5fl oz, 12 Pack", "Dymatize", False, "protein_shake"),
    ("Optimum Nutrition Gold Standard Protein Shake, Chocolate, 24g Protein, Ready-to-Drink, Low Sugar | Pack of 12", "optimum_nutrition", True, "protein_shake"),
    ("Max Protein Nutrition Shake with 30g of Protein, 1g of Sugar, French Vanilla, Liquid, 11 fl oz (Pack of 12)", "Ensure", False, "protein_shake"),
    ("Green Energy Drink", "Monster", False, "energy"),
    ("Fruit Punch Sports Drink Pet Bottle", "Gatorade", False, "hydration"),
    ("WWE Hydration Drink", "Prime Hydration", False, "hydration"),
    ("Pack Of 2 Hydralite Solution Salty Beverage With Sweetener Apple Flavor 200 Ml", "Hydralyte", False, "hydration"),
    ("Applied Nutrition ABE Ultimate Pre-Workout Energy Drink, Energy Flavour, 330ml", "applied_nutrition", False, "energy"),
    # not drinks / not ready to drink
    ("Turtle Food Stick – 250 ml, Protein-Rich & Calcium", "AQUAFIN", False, None),
    ("Three Layers Protein Powder Shake Exercise Bottle 500ml", "OUTAD", False, None),
    ("Protein Shaker Bottle", "Myprotein", False, None),
    ("PRIME 32 oz Blue Squeeze Sports Water Bottle, BPA Free, Dishwasher Safe", "Prime Hydration", False, None),
    ("Ultima Replenisher Electrolyte Drink Mix – Tropical Variety Pack, 20 Stickpacks", "ultima_replenisher", False, None),
    ("Hydration Drops with  Zero Calories and Zero Sugar, 120ml", "elete ELECTROLYTES", False, None),
    ("Bucked Up Buck Shot Pre-Workout Energy Shot, Watermelon - 59ml", "bucked_up", False, None),
    ("Clear Whey Protein Isolate Watermelon Flavor 875 G | 35 Servings", "Applied Nutrition", False, None),
    ("Isopure Protein Powder, Whey Protein Isolate, Post Workout Recovery Drink Mix, Prime Drink, 16 Servings", "isopure", False, None),
    ("Good Grip Hydrating Primer White", "SHEGLAM", False, None),
    ("Red Power Can", "Rita", False, None),
])
def test_classify_live_noon_titles(title, brand, rtd, segment):
    assert classify(title, brand, rtd) == segment


@pytest.mark.parametrize("title,rtd,segment", [
    # live Nahdi titles, 19 Dec 2026
    ("Bio-Synergy Skinny Protein Shake - Chocolate Flavor - 700 gm", False, None),
    ("Amix Isolyte Sport Drink Lemon-Lime 510 gm", False, None),
    ("Applied Nutrition Isotonic Energy Gels Variety Pack (Box of 6 Gels)", False, None),
    ("Atkins Rtd Strong Strawberry Protein Shake - 30 g - 4 pk", False, "protein_shake"),
    ("U Fit 50g High Protein Shake Banana (8 x 500 g)", True, "protein_shake"),
    ("Aquatein Protein Water Mango Pro Flavor - 500 ml", True, "protein_water"),
    ("Aquatein Electrolyte Water Guava Flavor - 300 ml", False, "hydration"),
])
def test_classify_live_nahdi_titles(title, rtd, segment):
    assert classify(title, None, rtd) == segment


def test_dash_pack():
    assert parse_size("U Fit 25g High Protein Shake Banana 10 - 330 ml") == (330, 10)
    assert parse_size("Leolyte 4X237 Ml") == (237, 4)


@pytest.mark.parametrize("title,ml,pack", [
    # live Danube titles, 23 Dec 2026
    ("Code Red Energy Drink 6*200ml", 200, 6),
    ("Red Bull Energy Drink 24*250ml", 250, 24),
    ("Almarai Protein Milk Lacto-Free Low Fat 2*400 ml", 400, 2),
    ("Code Red Energy Drink Mojito 240ml X 6", 240, 6),
])
def test_star_packs(title, ml, pack):
    assert parse_size(title) == (ml, pack)


@pytest.mark.parametrize("title,brand,segment", [
    ("Clear Men's Anti Dandruff Shampoo Red Bull Scalp Maxcharge 400ml", None, None),
    ("Herbal Essences Bio:Renew Hydrate Coconut Milk Shampoo, 400 ml", None, None),
    ("Prime Blender, 2 speeds & pulse with 2 Mills, power 400W, 1.5 L, White", "Prime", None),
    ("Prime Citrus Juicer 25W, 500ml, motor reverse option", "Prime", None),
    ("Yoko Facial Foam Milk Protein 100ml", None, None),
    ("Bite & More Protein Iced Coffee Caramel Macchiato 33g", None, None),
    ("Nada Power Milk Chocolate 40g Protein 425ml", "Nada", "protein_shake"),
    ("Grenade Protein Shake Cookies and Cream 330ml", "Grenade", "protein_shake"),
    ("Arla Protein Chocolate Shake 250ml", "Arla", "protein_shake"),
])
def test_live_supermarket_titles(title, brand, segment):
    assert classify(title, brand) == segment


def test_blue_raspberry_names_match():
    a = variant_key("Gatorade Sports Drink Cool Blue Raspberry 495ml")
    assert a == variant_key("Gatorade Blue Raspberry 495ml") == variant_key("Gatorade Cool Blue 495ml") == ("blueraspberry",)
