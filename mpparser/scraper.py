from __future__ import annotations

import asyncio
import logging
from dataclasses import dataclass, field

from .config import Config, Target
from .fetcher import FetchError, Fetcher, RobotsDisallowed
from .models import Item
from .parsers import PARSERS

log = logging.getLogger(__name__)


@dataclass
class TargetResult:
    target: Target
    items: list[Item] = field(default_factory=list)
    pages: int = 0
    error: str | None = None


async def scrape_target(fetcher: Fetcher, target: Target, max_pages: int) -> TargetResult:
    parser = PARSERS[target.source]
    result = TargetResult(target)
    seen: set[str] = set()
    for page in range(1, (target.max_pages or max_pages) + 1):
        url = parser.page_url(target.url, page)
        try:
            html = await fetcher.get_text(url)
        except RobotsDisallowed as exc:
            log.warning("%s: %s — пропускаю", target.name, exc)
            result.error = result.error or str(exc)
            break
        except FetchError as exc:
            log.error("%s: сторінка %d — %s", target.name, page, exc)
            result.error = str(exc)
            break
        page_items = [i for i in parser.parse_listing(html, url, target.name) if i.key not in seen]
        if not page_items:
            if page == 1:
                result.error = "На сторінці не знайдено товарів (змінилась розмітка або спрацював захист)"
                log.error("%s: %s", target.name, result.error)
            else:
                log.info("%s: сторінка %d порожня — кінець списку", target.name, page)
            break
        seen.update(i.key for i in page_items)
        result.items.extend(page_items)
        result.pages = page
        log.info("%s: сторінка %d — %d позицій", target.name, page, len(page_items))
    return result


async def run(config: Config, fetcher: Fetcher) -> list[TargetResult]:
    # Цілі на різних сайтах ідуть паралельно; запити до одного сайту — по черзі (див. Fetcher).
    tasks = [scrape_target(fetcher, t, config.max_pages) for t in config.targets]
    return list(await asyncio.gather(*tasks))
