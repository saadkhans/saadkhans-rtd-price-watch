"""Turn a retailer's product title into structured facts.

Everything here is pure and unit-tested (tests/test_textparse.py):
pack size, unit volume, brand, segment, and the flavour/variant key that
lets the same product be matched across retailers.
"""
from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
FL_OZ_ML = 29.5735

# ---------------------------------------------------------------- helpers

def norm(text: str) -> str:
    """Lowercase, unify unicode punctuation, collapse spaces."""
    text = unicodedata.normalize("NFKC", text or "")
    text = text.replace("×", "x").replace("–", "-").replace("—", "-").replace("®", "").replace("™", "")
    text = text.lower()
    text = re.sub(r"[\u2019'`]", "", text)
    text = re.sub(r"\s+", " ", text)
    return text.strip()


def slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", norm(text)).strip("-")


# ---------------------------------------------------------------- size + pack

_NUM = r"(\d+(?:[.,]\d+)?)"
_ML = r"(?:ml|mls|millilit(?:er|re)s?)"
_L = r"(?:l|ltr|ltrs|lit(?:er|re)s?)"
_UNIT = rf"(?:{_ML}|{_L}|fl\.?\s?oz)"
_SIZE_RE = re.compile(rf"(?<![\d.]){_NUM}\s*({_UNIT})(?![a-z])")

_PACK_RES = [
    # "12 x 500 ml", "6 x 1.5 litres", "4 x 250ml"
    re.compile(rf"(?<![\d.])(\d{{1,3}})\s*[x*]\s*{_NUM}\s*({_UNIT})(?![a-z])"),
    # "250ml x 4", "185ml x 30", "500 ml x 12 pcs"
    re.compile(rf"{_NUM}\s*{_UNIT}\s*[x*]\s*(\d{{1,3}})(?![\d.])"),
    # "Shake Banana 10 - 330 ml" (Nahdi style)
    re.compile(rf"(?<![\d.])(\d{{1,2}})\s+-\s+{_NUM}\s*({_UNIT})(?![a-z])"),
    # "pack of 12", "case of 24", "box of 6"
    re.compile(r"(?:pack|case|box|set|carton|tray)\s+of\s+(\d{1,3})(?![\d.])"),
    # "12 pack", "12-pack", "24 pcs", "6 cans", "12 bottles", "4 pieces"
    re.compile(r"(?<![\d.])(\d{1,3})\s*-?\s*(?:pack|pk|pcs|pc|pieces|piece|cans|can|bottles|bottle|count|ct)s?\b"),
]


def _to_ml(value: str, unit: str) -> float:
    v = float(value.replace(",", "."))
    unit = unit.replace(" ", "").replace(".", "")
    if unit.startswith("fl"):
        return round(v * FL_OZ_ML, 1)
    if re.fullmatch(_ML, unit):
        return v
    return v * 1000.0


def parse_size(title: str) -> tuple[float | None, int]:
    """Return (unit volume in ml, units in the pack). Volume is None if the
    title has no liquid volume at all (powders, bars, accessories)."""
    t = norm(title)
    unit_ml = None
    m = _SIZE_RE.search(t)
    if m:
        unit_ml = _to_ml(m.group(1), m.group(2))
        if unit_ml <= 0 or unit_ml > 10000:
            unit_ml = None

    if unit_ml is None:  # "16.9 Oz Bottle": ounces next to a bottle or can are fluid ounces
        om = re.search(rf"{_NUM}\s*oz\.?\s*(?:bottles?|cans?|pet)\b", t)
        if om:
            unit_ml = round(float(om.group(1).replace(",", ".")) * FL_OZ_ML, 1)

    pack = 1
    for i, rx in enumerate(_PACK_RES):
        pm = rx.search(t)
        if not pm:
            continue
        if i in (0, 2):
            pack = int(pm.group(1))
            unit_ml = _to_ml(pm.group(2), pm.group(3))
        elif i == 1:
            pack = int(pm.group(2))
        else:
            pack = int(pm.group(1))
        break
    if pack < 1 or pack > 200:
        pack = 1
    return unit_ml, pack


# ---------------------------------------------------------------- landscape

@dataclass(frozen=True)
class Brand:
    name: str
    aliases: tuple[str, ...]
    hint: str | None
    own: bool


@lru_cache(maxsize=1)
def landscape() -> dict:
    with open(ROOT / "config" / "landscape.yml", encoding="utf-8") as fh:
        data = yaml.safe_load(fh)
    own = {b.lower() for b in data.get("own_brands", [])}
    brands = []
    for b in data["brands"]:
        aliases = tuple(sorted({norm(a) for a in b.get("aliases", [])} | {norm(b["name"])}, key=len, reverse=True))
        brands.append(Brand(b["name"], aliases, b.get("hint"), b["name"].lower() in own))
    data["_brands"] = brands
    return data


@lru_cache(maxsize=1)
def _excluded_rx() -> re.Pattern:
    names = [re.escape(norm(n)) for n in landscape().get("exclude_brands", [])] or ["(?!x)x"]
    return re.compile(rf"(?<![\w])(?:{'|'.join(names)})(?![\w])")


def _alias_rx(alias: str) -> re.Pattern:
    return re.compile(rf"(?<![\w]){re.escape(alias)}(?![\w])")


@lru_cache(maxsize=4096)
def detect_brand(title: str, retailer_brand: str | None = None) -> Brand | None:
    t = norm(title)
    best: tuple[int, int, Brand] | None = None  # (position, -alias length, brand)
    for brand in landscape()["_brands"]:
        for alias in brand.aliases:
            m = _alias_rx(alias).search(t)
            if m:
                cand = (m.start(), -len(alias), brand)
                if best is None or cand[:2] < best[:2]:
                    best = cand
                break
    if best:
        return best[2]
    if retailer_brand:
        rb = norm(retailer_brand.replace("food_", "").replace("_", " "))
        for brand in landscape()["_brands"]:
            if rb in brand.aliases:
                return brand
    return None


def brand_name(title: str, retailer_brand: str | None = None) -> str:
    b = detect_brand(title, retailer_brand)
    if b:
        return b.name
    if retailer_brand:
        return retailer_brand.replace("food_", "").replace("_", " ").title()
    first = re.split(r"\s+", title.strip())[0] if title.strip() else "Unknown"
    return first.title()


# ---------------------------------------------------------------- segment

# Words that mean "not a ready-to-drink liquid" even when a volume is
# printed (bars, cookies and the like have no ml, so the volume check
# already drops them).
_NOT_RTD = re.compile(
    r"\b(powder|scoops?|servings?|serv|sachets?|tablets?|effervescent|stick ?packs?|sticks|capsules?|"
    r"gummies|gummy|gels?|drink mix|concentrate|syrup|drops|ice[- ]cream|frozen)\b"
)
# Words that only rule an item out when it has no volume (a bar or a
# cookie never prints ml, a protein milk with no size still says "milk").
_NOT_DRINK = re.compile(
    r"\b(bars?|cookies?|chips|crisps|pancakes?|cereal|oats|granola|pudding|wafer|biscuits?|cake|"
    r"candy|gum|food|treats?|snacks?|spread|cheese|isolate|whey protein \d)\b"
)
_DRINK = re.compile(
    r"\b(drinks?|shakes?|milk|water|beverages?|soda|laban|latte|coffee|smoothie|juice|cans?|"
    r"bottles?|pet|rtd|ready[- ]to[- ]drink|solution|isotonic)\b"
)
_WEIGHT = re.compile(rf"(?<![\d.]){_NUM}\s*(g|gm|gms|grams?|kg|kgs|lbs?)\b")
_RTD_WORDS = re.compile(r"\b(ready[- ]to[- ]drink|rtd)\b")
_ACCESSORY = re.compile(
    r"\b(shaker|tumbler|flask|infuser|stainless|insulated|bpa|tritan|sipper|lid|straws?|jug|"
    r"water bottle with|motivational|thermos|cooler bag|bottle holder|cup holder|mug|"
    # personal care and appliances that share a drink brand's name
    r"shampoo|conditioner|facial|face wash|cleanser|lotion|soap|deodorant|body wash|"
    r"blender|juicer|processor|coffee maker|kettle|mixer|\d+\s?w)\b"
)
_KW = {
    "protein_water": re.compile(r"\b(protein water|clear protein|clear whey|protein[- ]infused water|sparkling protein|protein soda|protein2o|protein 2o|hydration protein|protein hydration)\b"),
    "protein": re.compile(r"\b(protein|muscle milk|high[- ]protein|بروتين)\b"),
    "hydration": re.compile(r"\b(electrolytes?|hydration|hydrate|isotonic|sports? drinks?|rehydration|oral rehydration|ors\b|إلكترول)"),
    "energy": re.compile(r"\b(energy drinks?|energy shot|مشروب طاقة)\b"),
}


def _grams(m: re.Match) -> float:
    v = float(m.group(1).replace(",", "."))
    unit = m.group(2)
    return v * 1000 if unit.startswith("kg") else v * 453.6 if unit.startswith("lb") else v


def classify(title: str, retailer_brand: str | None = None, ready_to_drink: bool = False) -> str | None:
    """Return the segment id, or None if the item is not a tracked RTD drink."""
    t = norm(title)
    rtd = ready_to_drink or bool(_RTD_WORDS.search(t))
    unit_ml, _ = parse_size(t)
    if _ACCESSORY.search(t) or _excluded_rx().search(t):
        return None
    if _NOT_RTD.search(t) and not rtd:
        return None
    if unit_ml is not None and (unit_ml < 100 or unit_ml > 2500):
        return None  # shots, syrups and multi-litre water jugs are out of scope

    brand = detect_brand(title, retailer_brand)
    hint = brand.hint if brand else None
    drinkish = rtd or bool(_DRINK.search(t))
    if unit_ml is None:
        # no volume printed: keep it only if the title says it is a drink,
        # and not when it is sold by weight ("700 gm", "2 kg" = powder)
        if not drinkish or _NOT_DRINK.search(t):
            return None
        if not rtd and any(not re.match(r"\s*(?:of\s+)?(?:whey\s+)?(?:protein|بروتين)", t[m.end():])
                           for m in _WEIGHT.finditer(t)):
            return None   # "Iced Coffee 33g", "Shake 700 gm": sold by weight
    elif not (drinkish or hint):
        return None  # "Turtle Food Stick 250 ml, Protein-Rich"

    if _KW["protein_water"].search(t):
        return "protein_water"
    if _KW["protein"].search(t):
        if re.search(r"\bwater\b", t) and not re.search(r"\b(milk|shake|laban|latte|coffee)\b", t):
            return "protein_water"
        if hint == "protein_water":
            return "protein_water"   # "Protein2O Protein Isolate Hydration Drink"
        return "protein_shake"
    if _KW["energy"].search(t) or hint == "energy":
        if brand and brand.name == "Prime" and not re.search(r"\benergy\b", t):
            return "hydration"
        return "energy"
    if _KW["hydration"].search(t):
        return "hydration"
    if hint in ("hydration", "protein_water", "protein_shake"):
        return hint
    return None


# ---------------------------------------------------------------- variant key

_PHRASES = [
    (r"zero sugar|sugar zero|0 sugar|0% sugar", " zero "),
    (r"sugar[- ]free|no sugar|sugarfree", " sugarfree "),
    (r"no added sugar|fat[- ]free|0% fat|low fat|half fat", " "),
    (r"lactose[- ]free", " lactosefree "),
    (r"lemon[- ]lime", " lemonlime "),
    (r"fruit punch", " fruitpunch "),
    (r"cool blue raspberry|blue raspberry|cool blue|blue razz", " blueraspberry "),
    (r"mixed berr(?:y|ies)|berry blast|very berry", " mixedberry "),
    (r"passion ?fruit", " passionfruit "),
    (r"peanut butter", " peanutbutter "),
    (r"salted caramel", " saltedcaramel "),
    (r"pink grapefruit", " pinkgrapefruit "),
    (r"red rush", " redrush "),
    (r"mango loco", " mangoloco "),
    (r"cookies? (?:and|&|n) cream", " cookiescream "),
    (r"ice[d]? coffee", " coffee "),
    (r"cherry slushie", " cherryslushie "),
    (r"millions cola", " millionscola "),
    (r"glacier freeze", " glacierfreeze "),
    (r"tropical (?:burst|punch|mix|fruit)", " tropical "),
    (r"apple burst", " apple "),
]
_VOCAB = set("""
chocolate vanilla strawberry banana coffee caramel mocha latte cappuccino hazelnut dates date plain original
mango berry lemon lime orange grape tropical apple watermelon pineapple cherry peach cola mint coconut pomegranate
blueberry kiwi guava citrus lemonade grapefruit raspberry melon pear lychee ginger
zero sugarfree diet light lactosefree ultra white green red blue gold pink black purple yellow silver
max pro plus sparkling still power muscle kids
lemonlime fruitpunch blueraspberry mixedberry passionfruit peanutbutter saltedcaramel pinkgrapefruit redrush
mangoloco cookiescream cherryslushie millionscola glacierfreeze
""".split())
_SINGULAR = {"dates": "date", "berries": "berry"}


def variant_key(title: str) -> tuple[str, ...]:
    """Sorted flavour/variant tokens. Two titles of the same brand, volume and
    pack with the same key are treated as the same product."""
    t = norm(title)
    brand = detect_brand(title)
    if brand:  # "Red Bull" must not read as the colour red
        for alias in brand.aliases:
            t = _alias_rx(alias).sub(" ", t)
    for pat, rep in _PHRASES:
        t = re.sub(pat, rep, t)
    words = re.findall(r"[a-z]+", t)
    toks = {_SINGULAR.get(w, w) for w in words if _SINGULAR.get(w, w) in _VOCAB}
    if "date" in toks:
        toks.discard("dates")
    return tuple(sorted(toks))


def grams_protein(title: str) -> int | None:
    m = re.search(r"(\d{1,2})\s?g(?:m|rams?)?\s*(?:of\s+)?(?:whey\s+)?(?:protein|بروتين)", norm(title))
    return int(m.group(1)) if m else None
