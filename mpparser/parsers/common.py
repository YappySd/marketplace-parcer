from __future__ import annotations

import re
from urllib.parse import urljoin

_SPACES = "    "
PRICE_RE = re.compile(r"^\s*(\d[\d    ]*(?:[.,]\d{1,2})?)\s*(₴|грн\.?|\$|€)\s*$")
CURRENCIES = {"₴": "UAH", "грн": "UAH", "грн.": "UAH", "$": "USD", "€": "EUR"}


def parse_price(text: str) -> tuple[float | None, str | None]:
    """'42 999₴' -> (42999.0, 'UAH'); '408 459.40 грн.' -> (408459.4, 'UAH')."""
    if not text:
        return None, None
    match = PRICE_RE.match(text)
    if not match:
        return None, None
    number = match.group(1)
    for ch in _SPACES:
        number = number.replace(ch, "")
    number = number.replace(",", ".")
    try:
        value = float(number)
    except ValueError:
        return None, None
    return value, CURRENCIES.get(match.group(2), "UAH")


def clean_text(text: str | None) -> str:
    if not text:
        return ""
    return re.sub(r"\s+", " ", text.replace(" ", " ")).strip()


def absolute(base: str, href: str) -> str:
    return urljoin(base, href)
