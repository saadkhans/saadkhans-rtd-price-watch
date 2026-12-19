from scraper.adapters.carrefour import Carrefour
from scraper.adapters.lulu import Lulu
from scraper.adapters.nahdi import Nahdi
from scraper.adapters.noon import Noon

ADAPTERS = {a.id: a for a in (Noon, Carrefour, Nahdi, Lulu)}
