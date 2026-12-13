"""OLX: сторінки категорій і запитів виду /uk/elektronika/q-iphone-13/.

Картка оголошення — блок data-cy="l-card"; якщо OLX змінить атрибут, парсер
знаходить картки за посиланням /obyavlenie/...-ID<код>.html.
"""
from __future__ import annotations

import re
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

from selectolax.lexbor import LexborHTMLParser as HTMLParser, LexborNode as Node

from ..models import Item, Status
from .common import absolute, clean_text, parse_price

NAME = "olx"
AD_PATH_RE = re.compile(r"/obyavlenie/.*-ID(\w+)\.html")
PRICE_HINT_RE = re.compile(r"(грн|\$|€|Договірна|Договорная|Безкоштовно|Обмін)")
NEGOTIABLE_WORDS = ("Договірна", "Договорная")
LOCATION_DATE_RE = re.compile(r"^(?P<location>.+?)\s+-\s+(?P<date>(Сьогодні|Вчора|Сегодня|\d).+)$")


def page_url(base_url: str, page: int) -> str:
    if page <= 1:
        return base_url
    parts = urlsplit(base_url)
    query = [(k, v) for k, v in parse_qsl(parts.query) if k != "page"]
    query.append(("page", str(page)))
    return urlunsplit((parts.scheme, parts.netloc, parts.path, urlencode(query), ""))


def _cards(tree: HTMLParser) -> list[Node]:
    cards = tree.css('[data-cy="l-card"]')
    if cards:
        return cards
    found, seen = [], set()
    for a in tree.css("a[href]"):
        if not AD_PATH_RE.search(a.attributes.get("href") or ""):
            continue
        node = a
        for _ in range(4):  # піднімаємось до блоку, де є ціна
            if node.parent is None:
                break
            node = node.parent
            if PRICE_HINT_RE.search(node.text(separator=" ")):
                break
        if node.mem_id not in seen:
            seen.add(node.mem_id)
            found.append(node)
    return found


def _price(card: Node) -> tuple[float | None, str, bool]:
    node = card.css_first('[data-testid="ad-price"]')
    texts = [(clean_text(node.text(deep=False)), clean_text(node.text(separator=" ")))] if node else []
    texts += [(clean_text(p.text(deep=False)), clean_text(p.text(separator=" "))) for p in card.css("p")]
    for own, text in texts:
        if not text:
            continue
        negotiable = any(w in text for w in NEGOTIABLE_WORDS)
        value, currency = parse_price(own)
        if value is None:  # «14 500 грн. Договірна» в одному текстовому вузлі
            value, currency = parse_price(re.split("|".join(NEGOTIABLE_WORDS), text)[0].strip())
        if value is not None:
            return value, currency or "UAH", negotiable
        if negotiable or "Безкоштовно" in text or "Обмін" in text:
            return None, "UAH", negotiable
    return None, "UAH", False


def _location_date(card: Node) -> tuple[str, str]:
    node = card.css_first('[data-testid="location-date"]')
    texts = [clean_text(node.text())] if node else []
    texts += [clean_text(p.text()) for p in card.css("p")]
    for text in texts:
        match = LOCATION_DATE_RE.match(text)
        if match:
            return match["location"], match["date"]
    return "", ""


def parse_listing(html: str, page: str, target: str) -> list[Item]:
    tree = HTMLParser(html)
    items: dict[str, Item] = {}
    for card in _cards(tree):
        link = next(
            (a for a in card.css("a[href]") if AD_PATH_RE.search(a.attributes.get("href") or "")),
            None,
        )
        if link is None:
            continue
        url = absolute(page, link.attributes["href"]).split("?")[0]
        item_id = AD_PATH_RE.search(url).group(1)
        if item_id in items:  # VIP/ТОП-оголошення можуть повторюватись
            continue
        heading = card.css_first("h4, h6, h3")
        title = clean_text(heading.text() if heading else link.text())
        price, currency, negotiable = _price(card)
        location, posted = _location_date(card)
        items[item_id] = Item(
            source=NAME,
            target=target,
            item_id=item_id,
            title=title,
            url=url,
            price=price,
            currency=currency,
            negotiable=negotiable,
            status=Status.ACTIVE,
            location=location,
            posted=posted,
        )
    return list(items.values())
