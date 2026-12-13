from __future__ import annotations

import argparse
import asyncio
import logging
import sys
import time
from pathlib import Path

from . import __version__
from .config import load_config
from .export import export_all, write_google_sheet
from .fetcher import BrowserFetcher, Fetcher
from .history import apply_price_changes
from .scraper import run


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="mpparser",
        description="Збір цін і наявності з Rozetka та OLX у Excel, CSV або Google Таблицю.",
    )
    p.add_argument("-c", "--config", default="config.toml", help="шлях до конфігу (за замовчуванням config.toml)")
    p.add_argument("--max-pages", type=int, help="скільки сторінок брати з кожної підбірки")
    p.add_argument("--only", choices=["rozetka", "olx"], help="запустити лише одне джерело")
    p.add_argument("--browser", action="store_true", help="відкривати сторінки через Playwright (якщо сайт блокує)")
    p.add_argument("--show-browser", action="store_true", help="разом з --browser: показати вікно браузера")
    p.add_argument("-v", "--verbose", action="store_true")
    p.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    return p


def setup_logging(verbose: bool, output_dir: Path) -> None:
    output_dir.mkdir(parents=True, exist_ok=True)
    logging.basicConfig(
        level=logging.DEBUG if verbose else logging.INFO,
        format="%(asctime)s %(levelname)-7s %(message)s",
        datefmt="%H:%M:%S",
        handlers=[
            logging.StreamHandler(sys.stdout),
            logging.FileHandler(output_dir / "parser.log", encoding="utf-8"),
        ],
    )
    logging.getLogger("httpx").setLevel(logging.WARNING)


async def main_async(args: argparse.Namespace) -> int:
    config = load_config(args.config)
    if args.max_pages:
        config.max_pages = args.max_pages
    if args.only:
        config.targets = [t for t in config.targets if t.source == args.only]
    setup_logging(args.verbose, config.output_dir)
    log = logging.getLogger("mpparser")

    fetcher_cls = BrowserFetcher if args.browser else Fetcher
    extra = {"headless": not args.show_browser} if args.browser else {}
    started = time.monotonic()
    async with fetcher_cls(
        user_agent=config.user_agent,
        delay=config.delay,
        retries=config.retries,
        timeout=config.timeout,
        respect_robots=config.respect_robots,
        **extra,
    ) as fetcher:
        results = await run(config, fetcher)

    items = [i for r in results for i in r.items]
    changed = apply_price_changes(items, config.output_dir)
    files = export_all(items, results, config.output_dir, config.formats)
    if config.google_sheets:
        gs = config.google_sheets
        write_google_sheet(items, gs.spreadsheet_id, gs.worksheet, gs.credentials_file)

    log.info(
        "Готово за %.0f с: %d позицій, %d запитів, %d повторів, змінилась ціна у %d",
        time.monotonic() - started, len(items), fetcher.stats["requests"], fetcher.stats["retries"], changed,
    )
    for path in files:
        log.info("Файл: %s", path)
    failed = [r for r in results if r.error and not r.items]
    return 1 if failed and len(failed) == len(results) else 0


def main() -> None:
    args = build_parser().parse_args()
    sys.exit(asyncio.run(main_async(args)))


if __name__ == "__main__":
    main()
