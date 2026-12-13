"""Порівняння з попереднім запуском: показує, у кого змінилась ціна."""
from __future__ import annotations

import json
from pathlib import Path

from .models import Item

STATE_FILE = "last_prices.json"


def apply_price_changes(items: list[Item], output_dir: Path) -> int:
    path = output_dir / STATE_FILE
    previous: dict[str, float] = {}
    if path.exists():
        previous = json.loads(path.read_text(encoding="utf-8"))
    changed = 0
    for item in items:
        old = previous.get(item.key)
        if old is not None and item.price is not None and old != item.price:
            item.price_change = round(item.price - old, 2)
            changed += 1
    current = {i.key: i.price for i in items if i.price is not None}
    output_dir.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({**previous, **current}, ensure_ascii=False, indent=0), encoding="utf-8")
    return changed
