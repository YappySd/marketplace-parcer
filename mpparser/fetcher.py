"""HTTP-клієнт: паузи між запитами, повтори з наростаючою затримкою, robots.txt."""
from __future__ import annotations

import asyncio
import logging
import random
import time
from urllib.parse import urlsplit

import httpx

from .robots import RobotsRules

log = logging.getLogger(__name__)

RETRY_STATUSES = {429, 500, 502, 503, 504}


class FetchError(Exception):
    pass


class BlockedError(FetchError):
    """Сайт відповів 403 — найчастіше захист від ботів."""


class RobotsDisallowed(FetchError):
    pass


class Fetcher:
    def __init__(
        self,
        user_agent: str,
        delay: tuple[float, float] = (2.0, 4.0),
        retries: int = 4,
        timeout: float = 20.0,
        respect_robots: bool = True,
        transport: httpx.AsyncBaseTransport | None = None,
    ):
        self.user_agent = user_agent
        self.delay = delay
        self.retries = retries
        self.respect_robots = respect_robots
        self._client = httpx.AsyncClient(
            headers={
                "User-Agent": user_agent,
                "Accept-Language": "uk-UA,uk;q=0.9,en;q=0.6",
                "Accept": "text/html,application/xhtml+xml",
            },
            timeout=timeout,
            follow_redirects=True,
            http2=False,
            transport=transport,
        )
        self._robots: dict[str, RobotsRules] = {}
        self._host_locks: dict[str, asyncio.Lock] = {}
        self._last_request: dict[str, float] = {}
        self.stats = {"requests": 0, "retries": 0}

    async def __aenter__(self) -> "Fetcher":
        return self

    async def __aexit__(self, *exc) -> None:
        await self._client.aclose()

    async def _rules(self, url: str) -> RobotsRules:
        parts = urlsplit(url)
        origin = f"{parts.scheme}://{parts.netloc}"
        if origin not in self._robots:
            try:
                resp = await self._client.get(origin + "/robots.txt")
                text = resp.text if resp.status_code == 200 else ""
            except httpx.HTTPError as exc:
                log.warning("Не вдалося отримати robots.txt %s: %s", origin, exc)
                text = ""
            self._robots[origin] = RobotsRules.parse(text, self.user_agent)
        return self._robots[origin]

    async def _wait_turn(self, host: str, min_delay: float) -> None:
        """Не частіше одного запиту на хост за випадкову паузу з діапазону delay."""
        pause = max(random.uniform(*self.delay), min_delay)
        elapsed = time.monotonic() - self._last_request.get(host, 0.0)
        if elapsed < pause:
            await asyncio.sleep(pause - elapsed)
        self._last_request[host] = time.monotonic()

    async def get_text(self, url: str) -> str:
        host = urlsplit(url).netloc
        crawl_delay = 0.0
        if self.respect_robots:
            rules = await self._rules(url)
            if not rules.allowed(url):
                raise RobotsDisallowed(f"robots.txt забороняє {url}")
            crawl_delay = rules.crawl_delay or 0.0

        lock = self._host_locks.setdefault(host, asyncio.Lock())
        last_error: Exception | None = None
        for attempt in range(1, self.retries + 1):
            async with lock:
                await self._wait_turn(host, crawl_delay)
                self.stats["requests"] += 1
                try:
                    resp = await self._client.get(url)
                except (httpx.TimeoutException, httpx.TransportError) as exc:
                    last_error = exc
                    resp = None
            if resp is not None:
                if resp.status_code == 200:
                    return resp.text
                if resp.status_code == 403:
                    raise BlockedError(f"403 від {host}: спробуйте режим --browser")
                if resp.status_code == 404:
                    raise FetchError(f"404: {url}")
                if resp.status_code not in RETRY_STATUSES:
                    raise FetchError(f"HTTP {resp.status_code}: {url}")
                last_error = FetchError(f"HTTP {resp.status_code}")
            if attempt == self.retries:
                break
            backoff = _retry_after(resp) or min(60.0, 2 ** attempt + random.random())
            self.stats["retries"] += 1
            log.warning("%s — спроба %d/%d, чекаю %.1f с (%s)", url, attempt, self.retries, backoff, last_error)
            await asyncio.sleep(backoff)
        raise FetchError(f"Не вдалося завантажити {url} після {self.retries} спроб: {last_error}")


def _retry_after(resp: httpx.Response | None) -> float | None:
    if resp is None:
        return None
    value = resp.headers.get("Retry-After", "")
    return float(value) if value.isdigit() else None


class BrowserFetcher(Fetcher):
    """Те саме, але сторінку відкриває справжній браузер (Playwright).

    Потрібен, коли сайт віддає 403 звичайному HTTP-клієнту або домальовує товари скриптом.
    """

    def __init__(self, *args, headless: bool = True, **kwargs):
        super().__init__(*args, **kwargs)
        self.headless = headless
        self._pw = self._browser = self._context = None

    async def __aenter__(self) -> "BrowserFetcher":
        try:
            from playwright.async_api import async_playwright
        except ImportError as exc:  # pragma: no cover
            raise SystemExit("Встановіть Playwright: pip install playwright && playwright install chromium") from exc
        self._pw = await async_playwright().start()
        self._browser = await self._pw.chromium.launch(headless=self.headless)
        self._context = await self._browser.new_context(user_agent=self.user_agent, locale="uk-UA")
        return self

    async def __aexit__(self, *exc) -> None:
        if self._browser:
            await self._browser.close()
        if self._pw:
            await self._pw.stop()
        await super().__aexit__(*exc)

    async def get_text(self, url: str) -> str:  # pragma: no cover - потребує браузера
        host = urlsplit(url).netloc
        if self.respect_robots and not (await self._rules(url)).allowed(url):
            raise RobotsDisallowed(f"robots.txt забороняє {url}")
        last_error = None
        for attempt in range(1, self.retries + 1):
            await self._wait_turn(host, 0.0)
            self.stats["requests"] += 1
            page = await self._context.new_page()
            try:
                resp = await page.goto(url, wait_until="domcontentloaded")
                await page.wait_for_timeout(1500)
                if resp and resp.status == 403:
                    raise BlockedError(f"403 від {host} навіть у браузері")
                return await page.content()
            except BlockedError:
                raise
            except Exception as exc:  # noqa: BLE001
                last_error = exc
                self.stats["retries"] += 1
                await asyncio.sleep(min(60.0, 2 ** attempt))
            finally:
                await page.close()
        raise FetchError(f"Не вдалося завантажити {url}: {last_error}")
