from __future__ import annotations

import tomllib
from dataclasses import dataclass, field
from pathlib import Path

from .parsers import PARSERS

DEFAULT_UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/131.0 Safari/537.36"
)


@dataclass
class Target:
    source: str
    name: str
    url: str
    max_pages: int | None = None


@dataclass
class GoogleSheets:
    spreadsheet_id: str
    worksheet: str = "Товари"
    credentials_file: str = "service_account.json"


@dataclass
class Config:
    targets: list[Target]
    max_pages: int = 3
    delay: tuple[float, float] = (2.0, 4.0)
    retries: int = 4
    timeout: float = 20.0
    user_agent: str = DEFAULT_UA
    respect_robots: bool = True
    output_dir: Path = Path("output")
    formats: list[str] = field(default_factory=lambda: ["xlsx", "csv"])
    google_sheets: GoogleSheets | None = None


def load_config(path: str | Path) -> Config:
    with open(path, "rb") as fh:
        raw = tomllib.load(fh)
    settings = raw.get("settings", {})
    targets = []
    for t in raw.get("targets", []):
        if t.get("source") not in PARSERS:
            raise ValueError(f"Невідоме джерело {t.get('source')!r}; доступні: {', '.join(PARSERS)}")
        targets.append(Target(source=t["source"], name=t.get("name", t["url"]), url=t["url"], max_pages=t.get("max_pages")))
    if not targets:
        raise ValueError("У конфігу немає жодного [[targets]]")
    gs = raw.get("google_sheets")
    delay = settings.get("delay_seconds", [2.0, 4.0])
    return Config(
        targets=targets,
        max_pages=int(settings.get("max_pages", 3)),
        delay=(float(delay[0]), float(delay[1])),
        retries=int(settings.get("retries", 4)),
        timeout=float(settings.get("timeout", 20)),
        user_agent=settings.get("user_agent", DEFAULT_UA),
        respect_robots=bool(settings.get("respect_robots", True)),
        output_dir=Path(settings.get("output_dir", "output")),
        formats=list(settings.get("formats", ["xlsx", "csv"])),
        google_sheets=GoogleSheets(**gs) if gs and gs.get("spreadsheet_id") else None,
    )
