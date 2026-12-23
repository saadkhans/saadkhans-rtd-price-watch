from __future__ import annotations

import json
import logging
from dataclasses import dataclass, field

from scraper.browser import Blocked, BrowserSession
from scraper.models import Offer

log = logging.getLogger("scraper")


@dataclass
class RunStats:
    status: str = "ok"            # ok | partial | blocked | error | disabled
    requests: int = 0
    offers: int = 0
    errors: list = field(default_factory=list)
    sources: dict = field(default_factory=dict)   # source -> offers found


def json_array_after(text: str, key: str):
    """Decode the JSON array that follows `"key":[` in a larger text (used on
    Next.js page payloads). Returns None if the key is not there."""
    start = text.find(f'"{key}":[')
    if start < 0:
        return None
    i = start + len(key) + 3
    depth, j = 0, i
    while j < len(text):
        c = text[j]
        if c == '"':
            j += 1
            while text[j] != '"':
                j += 2 if text[j] == "\\" else 1
        elif c == "[":
            depth += 1
        elif c == "]":
            depth -= 1
            if depth == 0:
                return json.loads(text[i:j + 1])
        j += 1
    return None


class Adapter:
    id: str = ""

    def __init__(self, cfg: dict, shared_queries: list[str], defaults: dict):
        self.cfg = cfg
        self.name = cfg.get("name", self.id)
        self.origin = cfg["origin"]
        self.queries = cfg.get("queries", shared_queries)
        self.max_pages = int(cfg.get("max_pages", defaults.get("max_pages", 2)))
        self.delay = tuple(cfg.get("delay_seconds", defaults.get("delay_seconds", [1.5, 3.5])))

    async def collect(self, session: BrowserSession, stats: RunStats) -> list[Offer]:
        raise NotImplementedError

    # helpers shared by adapters -----------------------------------------
    @staticmethod
    def note(stats: RunStats, source: str, n: int) -> None:
        stats.sources[source] = stats.sources.get(source, 0) + n

    @staticmethod
    def error(stats: RunStats, source: str, exc: Exception) -> None:
        if isinstance(exc, Blocked):
            raise exc
        msg = f"{source}: {type(exc).__name__}: {str(exc)[:200]}"
        log.warning(msg)
        stats.errors.append(msg)

    @staticmethod
    def loads(text: str):
        try:
            return json.loads(text)
        except json.JSONDecodeError as exc:
            raise ValueError(f"not JSON ({text[:120]!r})") from exc
