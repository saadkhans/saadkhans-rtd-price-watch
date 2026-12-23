# RTD Shelf Watch KSA

A scraper that runs twice a day and records which ready-to-drink competitor
products sell fastest, which are running short in Saudi stores, and the
lowest price each one sells for online, plus a site that shows all three.

## Top sellers

Tamimi's per-store unit counts also show what sells. Each run compares every
store's count with the previous run (`data/sales/YYYY-MM.csv`): a fall is
counted as units sold; a store restocked in between counts nothing for that
stretch, so the figures are minimums. `scraper/sales.py` turns the last 7
days into units a day, sales value a day (units times Tamimi's price) and
litres a day, and ranks each category by value with each drink's share.
Tamimi has no "best selling" sort of its own, and none of the other stores
publish anything that shows sales.

## Spotting shortages

Two chains publish stock store by store:

- **Danube**: in stock or not, at each of the ~70 to 96 stores that carry an item
- **Tamimi**: units on hand at each of its ~36 stores

Every run records both (`data/stock/YYYY-MM.csv`). From those readings
`scraper/shortage.py` works out, per product:

| Measure | How |
|---|---|
| Availability | share of stores that carry it and have stock now |
| Week-on-week change | the same share 7 days ago |
| Sell-down | how fast Tamimi units fall, counting falls only (a restock isn't negative sales) |
| Days left | Tamimi units now divided by sell-down per day |

Status: **out** (no store has any), **short** (under half the stores),
**falling** (availability down 15+ points in a week, or under 7 days of
Tamimi stock left), **watch** (under three quarters, or under 14 days).

What it can't see: distributors, other chains, small groceries, and stock
that sells out and is restocked between two runs. Sell-down needs two
readings 10+ hours apart; the weekly trend needs 7 days of readings.
Some Tamimi store codes report exactly the same stock as another code; the
scraper detects those pairs and counts them once.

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

`.github/workflows/scrape.yml` runs at 06:17 and 21:17 Riyadh time, after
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
| `data/history/YYYY-MM.csv` | one row per listing per run, the price history |
| `data/stock/YYYY-MM.csv` | one row per Danube or Tamimi listing per run: stores carrying it, stores with stock, Tamimi units |
| `data/stock/latest_stores.json` | Tamimi units per store, newest run (the baseline for the next sales count) |
| `data/sales/YYYY-MM.csv` | per Tamimi listing per run: hours since the last run, units sold, stores restocked |
| `data/catalog.json` | product ids and which listing belongs to which product |
| `data/runs/latest.json` | per retailer: status, requests, items found, errors |
| `docs/latest.csv` | today's prices as a spreadsheet (also linked from the site) |
| `docs/stock.csv` | today's shortage status per product, with the reasons |
| `docs/top_sellers.csv` | top sellers per category: units, SAR and litres a day, share of the category |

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
