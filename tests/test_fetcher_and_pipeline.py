import httpx
import pytest
from openpyxl import load_workbook

import mpparser.fetcher as fetcher_mod
from mpparser.config import Config, Target
from mpparser.export import export_all
from mpparser.fetcher import BlockedError, FetchError, Fetcher, RobotsDisallowed
from mpparser.history import apply_price_changes
from mpparser.scraper import run

ROBOTS = "User-agent: *\nDisallow: */search/\nDisallow: /*?*\n"


@pytest.fixture(autouse=True)
def no_sleep(monkeypatch):
    slept = []

    async def fake_sleep(seconds):
        slept.append(seconds)

    monkeypatch.setattr(fetcher_mod.asyncio, "sleep", fake_sleep)
    return slept


def make_fetcher(handler, **kwargs):
    return Fetcher("test-agent", delay=(0, 0), transport=httpx.MockTransport(handler), **kwargs)


async def test_retries_then_succeeds(no_sleep):
    calls = {"n": 0}

    def handler(request):
        if request.url.path == "/robots.txt":
            return httpx.Response(200, text=ROBOTS)
        calls["n"] += 1
        if calls["n"] < 3:
            return httpx.Response(503 if calls["n"] == 1 else 429, headers={"Retry-After": "7"})
        return httpx.Response(200, text="ok")

    async with make_fetcher(handler) as f:
        assert await f.get_text("https://shop.example/ua/c1/") == "ok"
        assert f.stats == {"requests": 3, "retries": 2}
    assert 7.0 in no_sleep  # врахували Retry-After


async def test_gives_up_after_retries():
    def handler(request):
        if request.url.path == "/robots.txt":
            return httpx.Response(404)
        raise httpx.ConnectTimeout("timeout", request=request)

    async with make_fetcher(handler, retries=3) as f:
        with pytest.raises(FetchError, match="після 3 спроб"):
            await f.get_text("https://shop.example/ua/c1/")
        assert f.stats["requests"] == 3


async def test_blocked_and_robots():
    def handler(request):
        if request.url.path == "/robots.txt":
            return httpx.Response(200, text=ROBOTS)
        return httpx.Response(403)

    async with make_fetcher(handler) as f:
        with pytest.raises(RobotsDisallowed):
            await f.get_text("https://shop.example/ua/search/?text=x")
        with pytest.raises(BlockedError):
            await f.get_text("https://shop.example/ua/c1/")
        assert f.stats["requests"] == 1  # заборонений robots.txt запит навіть не відправлявся


async def test_full_pipeline(fixture_text, tmp_path):
    pages = {
        "/ua/notebooks/c80004/top-sales=true/": fixture_text("rozetka_page1.html"),
        "/ua/notebooks/c80004/page=2;top-sales=true/": fixture_text("rozetka_page2.html"),
        "/ua/notebooks/c80004/page=3;top-sales=true/": "<html><body>Нічого</body></html>",
        "/uk/elektronika/q-iphone-13/": fixture_text("olx_page1.html"),
    }

    def handler(request):
        if request.url.path == "/robots.txt":
            return httpx.Response(200, text=fixture_text("rozetka_robots.txt"))
        if request.url.host == "www.olx.ua" and request.url.params.get("page") == "2":
            return httpx.Response(200, text="<html></html>")
        body = pages.get(request.url.path)
        return httpx.Response(200, text=body) if body else httpx.Response(404)

    config = Config(
        targets=[
            Target("rozetka", "Ноутбуки", "https://rozetka.com.ua/ua/notebooks/c80004/top-sales=true/"),
            Target("olx", "iPhone 13", "https://www.olx.ua/uk/elektronika/q-iphone-13/"),
        ],
        max_pages=5,
        output_dir=tmp_path,
    )
    async with make_fetcher(handler) as f:
        results = await run(config, f)

    rozetka_res, olx_res = results
    assert (rozetka_res.pages, len(rozetka_res.items), rozetka_res.error) == (2, 4, None)
    assert (olx_res.pages, len(olx_res.items)) == (1, 3)

    items = [i for r in results for i in r.items]
    assert apply_price_changes(items, tmp_path) == 0
    items[0].price -= 1000
    assert apply_price_changes(items, tmp_path) == 1 and items[0].price_change == -1000

    xlsx, csv_path = export_all(items, results, tmp_path, ["xlsx", "csv"])
    wb = load_workbook(xlsx)
    rows = list(wb["Товари"].values)
    assert rows[0][:4] == ("Джерело", "Підбірка", "Назва", "Ціна")
    assert len(rows) == 1 + 7
    assert wb["Товари"]["C2"].hyperlink.target.endswith("/p622282709/")
    summary = list(wb["Зведення"].values)
    assert summary[1][:4] == ("rozetka", "Ноутбуки", 2, 4)
    assert csv_path.read_text(encoding="utf-8-sig").splitlines()[0].startswith("Джерело,Підбірка,Назва")
