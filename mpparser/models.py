from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone


class Status:
    IN_STOCK = "в наявності"
    ENDING = "закінчується"
    OUT_OF_STOCK = "немає в наявності"
    EXPECTED = "очікується"
    ACTIVE = "активне оголошення"
    UNKNOWN = "невідомо"


@dataclass
class Item:
    source: str
    target: str
    item_id: str
    title: str
    url: str
    price: float | None = None
    old_price: float | None = None
    currency: str = "UAH"
    status: str = Status.UNKNOWN
    negotiable: bool = False
    location: str = ""
    posted: str = ""
    price_change: float | None = None
    scraped_at: str = field(
        default_factory=lambda: datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds")
    )

    @property
    def key(self) -> str:
        return f"{self.source}:{self.item_id}"

    @property
    def discount_percent(self) -> float | None:
        if self.price and self.old_price and self.old_price > self.price:
            return round((1 - self.price / self.old_price) * 100, 1)
        return None

    def to_dict(self) -> dict:
        data = asdict(self)
        data["discount_percent"] = self.discount_percent
        return data
