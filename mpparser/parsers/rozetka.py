"""Rozetka: сторінки категорій (плитка товарів).

Розбір спирається на структуру сторінки, а не на CSS-класи, які Rozetka часто міняє:
кожен товар — це <article> з посиланням виду /p<ID>/ і цінами виду «42 999₴».
"""
from __future__ import annotations

import re
from urllib.parse import urlsplit, urlunsplit

from selectolax.lexbor import LexborHTMLParser as HTMLParser, LexborNode as Node

from ..models import Item, Status
from .common import absolute, clean_text, parse_price

NAME = "rozetka"
PRODUCT_PATH_RE = re.compile(r"/p(\d+)/?$")
SERVICE_PHRASES = ("Безкоштовна доставка", "Переглянути товар у кольорі")
STATUS_PHRASES = (
    ("Немає в наявності", Status.OUT_OF_STOCK),
    ("Закінчується", Status.ENDING),
    ("Очікується", Status.EXPECTED),
    ("Готовий до відправлення", Status.IN_STOCK),
    ("Є в наявності", Status.IN_STOCK),
)


def page_url(base_url: str, page: int) -> str:
    """Rozetka пише номер сторінки в шляху: /c80004/page=2/ або /c80004/page=2;producer=asus/."""
    if page <= 1:
        return base_url
    parts = urlsplit(base_url)
    segments = [s for s in parts.path.split("/") if s]
    cat_idx = next((i for i, s in enumerate(segments) if re.fullmatch(r"c\d+", s)), None)
    if cat_idx is None:
        raise ValueError(f"Не схоже на категорію Rozetka: {base_url}")
    if cat_idx + 1 < len(segments):
        filters = [f for f in segments[cat_idx + 1].split(";") if not f.startswith("page=")]
        segments[cat_idx + 1] = ";".join([f"page={page}", *filters])
    else:
        segments.append(f"page={page}")
    path = "/" + "/".join(segments) + "/"
    return urlunsplit((parts.scheme, parts.netloc, path, "", ""))


def _product_links(card: Node, page: str) -> list[tuple[str, Node]]:
    links = []
    for a in card.css("a[href]"):
        href = absolute(page, a.attributes.get("href") or "")
        if PRODUCT_PATH_RE.search(urlsplit(href).path):
            links.append((href, a))
    return links


def _title(links: list[tuple[str, Node]], card: Node) -> str:
    candidates = []
    for _, a in links:
        if a.attributes.get("title"):
            candidates.append(a.attributes["title"])
        text = clean_text(a.text(deep=True, separator=" "))
        for phrase in SERVICE_PHRASES:
            if text.startswith(phrase):
                text = ""
            text = text.replace(phrase, "").strip()
        if text:
            candidates.append(text)
    for img in card.css("img[alt]"):
        alt = clean_text(img.attributes.get("alt"))
        if alt and not alt.startswith(SERVICE_PHRASES):
            candidates.append(alt)
    return max(candidates, key=len) if candidates else ""


def _prices(card: Node) -> list[tuple[float, str]]:
    found = []
    for node in card.traverse(include_text=False):
        own_text = clean_text(node.text(deep=False))
        value, currency = parse_price(own_text)
        if value is not None:
            found.append((value, currency))
    return found


def _status(card_text: str, has_price: bool) -> str:
    for phrase, status in STATUS_PHRASES:
        if phrase in card_text:
            return status
    return Status.IN_STOCK if has_price else Status.UNKNOWN


def parse_listing(html: str, page: str, target: str) -> list[Item]:
    tree = HTMLParser(html)
    items: dict[str, Item] = {}
    for card in tree.css("article"):
        links = _product_links(card, page)
        if not links:
            continue
        url = links[0][0]
        item_id = PRODUCT_PATH_RE.search(urlsplit(url).path).group(1)
        if item_id in items:
            continue
        prices = _prices(card)
        price = old_price = None
        currency = "UAH"
        if prices:
            price, currency = prices[-1]
            if len(prices) > 1 and prices[0][0] > price:
                old_price = prices[0][0]
        items[item_id] = Item(
            source=NAME,
            target=target,
            item_id=item_id,
            title=_title(links, card),
            url=url,
            price=price,
            old_price=old_price,
            currency=currency,
            status=_status(clean_text(card.text(separator=" ")), price is not None),
        )
    return list(items.values())
