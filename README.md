# RTD Price Watch KSA

A daily scraper that records the best-selling ready-to-drink competitor
products in Saudi Arabia and the lowest price each one sells for online,
plus a demo site that lists them.

**Live site:** https://saadkhans.github.io/saadkhans-rtd-price-watch/

Segments tracked first (config/landscape.yml):

- Protein water: against Aquatein PRO and MAX
- Protein shakes and milk
- Electrolyte and sports drinks: against Aqualytes
- Energy drinks: price context

Retailers (config/retailers.yml): Nahdi, Danube, Tamimi Markets and Panda are read every day.
noon, Carrefour KSA and LuLu KSA refuse automated visits from GitHub's servers, so they are
logged as blocked and skipped. Othaim, Farm and Nana have no web shop; Al Dawaa blocks too.

## How it runs

`.github/workflows/scrape.yml` runs every day at 06:17 Riyadh time, after
every change to the scraper or its config, and on demand (Actions tab,
"Scrape prices", Run workflow). Each run:

1. opens one Chromium tab per retailer and runs the searches and category
   pages in the config;
2. keeps ready-to-drink items only (drops powders, tablets, bars, bottles
   and other accessories) and assigns each to a segment;
3. matches the same drink across retailers by brand, flavour, volume and
   pack size, under a product id that stays the same run after run;
4. scores best sellers from each retailer's own ranking, how many
   retailers stock the product, best-seller badges and review counts;
5. commits the records and rebuilds the site data.

## Records

| File | What it holds |
|---|---|
| `data/latest_offers.json` | every tracked listing with its newest price |
| `data/history/YYYY-MM.csv` | one row per listing per day, the price history |
| `data/catalog.json` | product ids and which listing belongs to which product |
| `data/runs/latest.json` | per retailer: status, requests, items found, errors |
| `docs/latest.csv` | today's prices as a spreadsheet (also linked from the site) |

If a retailer blocks a run, its last good listings stay on the site for up
to 7 days, marked with the time they were checked.

## Changing what is tracked

- New brand: add it under `brands` in `config/landscape.yml` (with a `hint`
  segment if its product names don't say what they are).
- New search term: add it to `queries` in `config/retailers.yml`, globally
  or for one retailer.
- New retailer: add an adapter in `scraper/adapters/` with a parser test in
  `tests/`, then list it in `config/retailers.yml`.

## Run it on your own computer

```bash
python -m venv .venv && . .venv/bin/activate      # Windows: .venv\Scripts\activate
pip install -r requirements.txt
python -m playwright install chromium
python -m pytest -q                 # parser tests
python -m scraper.run --headed      # watch it work; --only noon for one store
python -m scraper.build_site
python -m http.server -d docs 8000  # then open http://localhost:8000
```

See [STACK.md](STACK.md) for the open-source scraping projects reviewed and
why these were picked.
