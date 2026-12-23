"""One polite browser tab per retailer.

The tab opens the retailer's home page once, then calls the same
endpoints the website calls (same origin, same cookies). If the site
answers with a block or a bot check, the retailer is stopped for this run
and the reason is logged. Nothing here tries to get around a block.
"""
from __future__ import annotations

import asyncio
import random
import re
import time
from dataclasses import dataclass, field

BLOCK_STATUSES = {401, 403, 429}
_BLOCK_TEXT = re.compile(
    r"access denied|captcha|are you a (?:human|robot)|robot check|request unsuccessful|"
    r"pardon our interruption|incapsula|perimeterx|px-captcha|verify you are human|bot detection",
    re.I,
)

# How a bot-protection layer usually refuses a browser it won't serve:
# the connection is dropped before any page comes back.
_REFUSALS = ("ERR_HTTP2_PROTOCOL_ERROR", "ERR_CONNECTION_RESET", "ERR_EMPTY_RESPONSE",
             "ERR_CONNECTION_CLOSED", "ERR_CONNECTION_REFUSED")

_FETCH_JS = """
async ({url, method, body, headers}) => {
  try {
    const r = await fetch(url, {method, body, headers, credentials: 'include'});
    return {status: r.status, url: r.url, text: await r.text()};
  } catch (e) {
    return {status: 0, url, text: String(e)};
  }
}
"""


class Blocked(Exception):
    """The retailer refused us. Stop this retailer for the run."""


@dataclass
class Response:
    status: int
    url: str
    text: str


def looks_blocked(status: int, text: str) -> bool:
    if status in BLOCK_STATUSES:
        return True
    return len(text) < 20000 and bool(_BLOCK_TEXT.search(text))


@dataclass
class BrowserSession:
    context: object                    # playwright BrowserContext
    retailer: str
    origin: str
    delay: tuple[float, float] = (1.5, 3.5)
    requests: int = 0
    errors: list = field(default_factory=list)
    page: object = None
    _last: float = 0.0

    async def open(self) -> None:
        self.page = await self.context.new_page()
        resp = None
        for attempt in (1, 2):   # one retry for a network hiccup, no more
            try:
                resp = await self.page.goto(self.origin, wait_until="domcontentloaded", timeout=60000)
                self.requests += 1
                break
            except Exception as exc:  # noqa: BLE001
                self.requests += 1
                refused = any(code in str(exc) for code in _REFUSALS)
                if attempt == 2 or not refused:
                    if refused:
                        raise Blocked(f"site refused the connection ({str(exc).splitlines()[0]})") from exc
                    raise
                await asyncio.sleep(20)
        status = resp.status if resp else 0
        await self.page.wait_for_timeout(4000)   # let the site set its cookies
        html = await self.page.content()
        if looks_blocked(status, html):
            raise Blocked(f"home page answered {status}: {html[:300]!r}")
        self._last = time.monotonic()

    async def _pause(self) -> None:
        wait = random.uniform(*self.delay) - (time.monotonic() - self._last)
        if wait > 0:
            await asyncio.sleep(wait)

    async def fetch(self, url: str, method: str = "GET", body: str | None = None,
                    headers: dict | None = None) -> Response:
        await self._pause()
        res = await self.page.evaluate(_FETCH_JS, {"url": url, "method": method, "body": body,
                                                   "headers": headers or {}})
        self._last = time.monotonic()
        self.requests += 1
        r = Response(res["status"], res["url"], res["text"])
        if looks_blocked(r.status, r.text):
            raise Blocked(f"{url} answered {r.status}: {r.text[:300]!r}")
        return r

    async def api(self, url: str, method: str = "GET", body: str | None = None,
                  headers: dict | None = None) -> Response:
        """Call a retailer's search provider (Algolia, Constructor) from the
        browser session itself. Used only after the retailer's own home page
        has loaded without a block; the page's cross-site rules would
        otherwise stop these calls in a headless browser."""
        await self._pause()
        kw = {"headers": headers or {}, "timeout": 60000}
        if body is not None:
            kw["data"] = body
        req = self.context.request
        resp = await (req.post(url, **kw) if method == "POST" else req.get(url, **kw))
        text = await resp.text()
        self._last = time.monotonic()
        self.requests += 1
        r = Response(resp.status, resp.url, text)
        if looks_blocked(r.status, r.text):
            raise Blocked(f"{url} answered {r.status}: {r.text[:300]!r}")
        return r

    async def resource_urls(self, url: str, pattern: str) -> list[str]:
        """Open a page and list the requests it made that contain `pattern`
        (used to rediscover an endpoint after a site redeploy)."""
        await self._pause()
        await self.page.goto(url, wait_until="domcontentloaded", timeout=60000)
        await self.page.wait_for_timeout(5000)
        self._last = time.monotonic()
        self.requests += 1
        names = await self.page.evaluate("() => performance.getEntriesByType('resource').map(r => r.name)")
        return [n for n in names if pattern in n]

    async def close(self) -> None:
        if self.page:
            await self.page.close()
