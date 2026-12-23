"""One-off check: can the scraper reach a retailer from GitHub's servers?

Opens each home page once, then makes one sample product request from
inside that page, and writes what came back to data/probe/latest.json.
Nothing here retries or works around a refusal.

    python -m tools.probe
"""
import asyncio
import json
from datetime import datetime, timezone
from pathlib import Path

from playwright.async_api import async_playwright

from scraper.browser import looks_blocked

ALGOLIA = ("https://1D2IEWLQAD-dsn.algolia.net/1/indexes/spree_products/query", {
    "X-Algolia-Application-Id": "1D2IEWLQAD", "X-Algolia-API-Key": "87ca3b6b2ce56f0bb76fc194a8d170e2",
    "Content-Type": "application/json"})
SITES = {
    "danube": ("https://danube.sa/en", ALGOLIA[0], "POST", json.dumps({"params": "query=gatorade&hitsPerPage=5&filters=tenant_id%20%3D%201"}), ALGOLIA[1], '"full_name_en"'),
    "tamimi": ("https://www.tamimimarkets.com/", "https://ac.cnstrc.com/search/gatorade?key=key_87HUpZO6lbVJRtwV&section=Products&page=1&num_results_per_page=5&us=V152", "GET", None, {}, '"variation_id"'),
}
JS = """async ({url, method, body, headers}) => { try { const r = await fetch(url, {method, body, headers, credentials: 'include'}); return {status: r.status, text: await r.text()}; } catch (e) { return {status: 0, text: String(e)}; } }"""


async def probe(ctx, name, home, url, method, body, headers, marker):
    out = {"home": home}
    page = await ctx.new_page()
    try:
        resp = await page.goto(home, wait_until="domcontentloaded", timeout=60000)
        await page.wait_for_timeout(8000)
        html = await page.content()
        out["home_status"] = resp.status if resp else 0
        out["home_blocked"] = looks_blocked(out["home_status"], html)
        out["home_title"] = await page.title()
        if not out["home_blocked"]:
            r = await page.evaluate(JS, {"url": url, "method": method, "body": body, "headers": headers})
            out["data_status"] = r["status"]
            out["data_bytes"] = len(r["text"])
            out["data_has_products"] = marker in r["text"]
            out["data_blocked"] = looks_blocked(r["status"], r["text"])
            if not out["data_has_products"]:
                out["data_head"] = r["text"][:300]
            # same request made by the browser context itself (shares the
            # site's cookies, not subject to the page's cross-site rules)
            kw = {"headers": headers}
            if body:
                kw["data"] = body
            api = await (ctx.request.post(url, **kw) if method == "POST" else ctx.request.get(url, **kw))
            text = await api.text()
            out["api_status"] = api.status
            out["api_has_products"] = marker in text
            if not out["api_has_products"]:
                out["api_head"] = text[:300]
    except Exception as exc:  # noqa: BLE001
        out["error"] = str(exc).splitlines()[0][:300]
    await page.close()
    return name, out


async def main():
    async with async_playwright() as p:
        browser = await p.chromium.launch()
        ctx = await browser.new_context(locale="en-US", timezone_id="Asia/Riyadh")
        results = dict(await asyncio.gather(*(probe(ctx, n, *v) for n, v in SITES.items())))
        await browser.close()
    path = Path("data/probe/latest.json")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"at": datetime.now(timezone.utc).isoformat(), "sites": results}, indent=1))
    print(json.dumps(results, indent=1))


if __name__ == "__main__":
    asyncio.run(main())
