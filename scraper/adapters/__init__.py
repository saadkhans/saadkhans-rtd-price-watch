from scraper.adapters.carrefour import Carrefour
from scraper.adapters.danube import Danube
from scraper.adapters.lulu import Lulu
from scraper.adapters.nahdi import Nahdi
from scraper.adapters.noon import Noon
from scraper.adapters.panda import Panda
from scraper.adapters.tamimi import Tamimi

ADAPTERS = {a.id: a for a in (Noon, Carrefour, Nahdi, Lulu, Danube, Tamimi, Panda)}
