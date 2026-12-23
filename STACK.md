# Scraping stack

Nine well-known open-source scraping projects were downloaded and reviewed
for this build (snapshots taken 19 Dec 2026). Four are used; the rest are
listed with the reason they were left out, so the choice can be revisited.

| Project | Snapshot | Used | Role here / why not |
|---|---|---|---|
| [microsoft/playwright-python](https://github.com/microsoft/playwright-python) | a57627a | Yes | Runs a real Chromium tab per retailer. Every request goes through that tab, so it carries the site's own cookies exactly as a shopper's browser would. |
| [scrapy/parsel](https://github.com/scrapy/scrapy) (Scrapy's selector library) | 585bfec | Yes | CSS/XPath parsing of LuLu's server-rendered result pages. |
| [scrapinghub/price-parser](https://github.com/scrapinghub/price-parser) | 80bd24f | Yes | Turns price text such as "4.99 " or "1,250.00 SAR" into numbers. |
| [scrapinghub/extruct](https://github.com/scrapinghub/extruct) | d24f541 | Not yet | schema.org / JSON-LD reader. The four retailers tracked now publish no product JSON-LD on result pages; useful when adding brand DTC stores. |
| [scrapy/scrapy](https://github.com/scrapy/scrapy) | 585bfec | No | Best for crawling thousands of pages. Here it is ~80 targeted requests a day, all needing a browser session, so a crawler framework adds weight without accuracy. |
| [apify/crawlee-python](https://github.com/apify/crawlee-python) | 23d03cb | No | Same reasoning as Scrapy; its queue and proxy rotation are not needed at this volume. |
| [unclecode/crawl4ai](https://github.com/unclecode/crawl4ai) | 67b33bd | No | Strong for turning pages into Markdown for LLMs. Its LLM extraction defaults to OpenAI-style providers, and the retailers here already return clean JSON, so it is not needed. |
| [D4Vinci/Scrapling](https://github.com/D4Vinci/Scrapling) | dc33a21 | No | Adaptive selectors that survive layout changes. Promising for LuLu if its markup changes often; its stealth/anti-bot features are deliberately not used. |
| [alirezamika/autoscraper](https://github.com/alirezamika/autoscraper) | 68a8181 | No | Learns selectors from examples. Fast to set up, but guesses wrong on pages with many prices per card (sale vs. struck-through), which is exactly where accuracy matters. |
| [lexiforest/curl_cffi](https://github.com/lexiforest/curl_cffi) | 0eeb84e | No | Imitates a browser's network fingerprint. Not used: the scraper does not disguise itself to get past bot protection. |

## Why accuracy comes from the data source, not the library

Each adapter reads the data the retailer's own website uses to draw its
product cards, not the visual markup:

| Retailer | What is read |
|---|---|
| noon | the catalog search JSON the noon site calls |
| Carrefour KSA | the product records Next.js streams into category and search pages |
| Nahdi | the product search JSON behind Nahdi's search box |
| LuLu KSA | the result cards on server-rendered search pages |
| Danube | the Algolia product search behind danube.sa (it also has a 7-day purchases field; it read 0 for every drink on 23 Dec 2026, so it does not move the ranking yet) |
| Tamimi Markets | the Constructor.io product search behind tamimimarkets.com, incl. barcodes |
| Panda | the product records Next.js streams into panda.sa search pages, incl. barcodes |

That gives exact prices, struck-through prices, stock flags, seller names,
ratings and best-seller badges, with no OCR or guessing. Each parser is
tested against a captured response in `tests/fixtures/`.

## Rules the scraper keeps

- One request at a time per retailer, 1.5 to 3.5 seconds apart, two result
  pages per search at most.
- A block (HTTP 401/403/429 or a bot check) stops that retailer for the run
  and is logged in `data/runs/latest.json`. No CAPTCHA solving, no proxy
  rotation, no fingerprint spoofing.
- Amazon.sa is not tracked.
