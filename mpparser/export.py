from __future__ import annotations

import csv
import logging
from datetime import datetime
from pathlib import Path
from statistics import mean

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

from .models import Item, Status
from .scraper import TargetResult

log = logging.getLogger(__name__)

COLUMNS = [
    ("Джерело", "source", 10),
    ("Підбірка", "target", 24),
    ("Назва", "title", 60),
    ("Ціна", "price", 12),
    ("Стара ціна", "old_price", 12),
    ("Знижка, %", "discount_percent", 10),
    ("Валюта", "currency", 8),
    ("Наявність", "status", 18),
    ("Договірна", "negotiable", 10),
    ("Місто", "location", 22),
    ("Опубліковано", "posted", 20),
    ("Зміна ціни", "price_change", 12),
    ("Посилання", "url", 45),
    ("ID", "item_id", 14),
    ("Зібрано", "scraped_at", 22),
]
HEADER_FILL = PatternFill("solid", fgColor="1F4E78")
STATUS_FILLS = {
    Status.OUT_OF_STOCK: PatternFill("solid", fgColor="F8D7DA"),
    Status.ENDING: PatternFill("solid", fgColor="FFF3CD"),
}


def _row(item: Item) -> list:
    data = item.to_dict()
    row = []
    for _, key, _ in COLUMNS:
        value = data.get(key)
        if key == "negotiable":
            value = "так" if value else ""
        row.append("" if value is None else value)
    return row


def write_csv(items: list[Item], path: Path) -> Path:
    with open(path, "w", newline="", encoding="utf-8-sig") as fh:  # BOM — щоб Excel відкрив кирилицю
        writer = csv.writer(fh)
        writer.writerow([c[0] for c in COLUMNS])
        writer.writerows(_row(i) for i in items)
    return path


def write_xlsx(items: list[Item], results: list[TargetResult], path: Path) -> Path:
    wb = Workbook()
    ws = wb.active
    ws.title = "Товари"
    ws.append([c[0] for c in COLUMNS])
    for cell in ws[1]:
        cell.font = Font(bold=True, color="FFFFFF")
        cell.fill = HEADER_FILL
        cell.alignment = Alignment(vertical="center", wrap_text=True)
    keys = [c[1] for c in COLUMNS]
    for item in items:
        ws.append(_row(item))
        r = ws.max_row
        title_cell = ws.cell(r, keys.index("title") + 1)
        title_cell.hyperlink = item.url
        title_cell.font = Font(color="0563C1", underline="single")
        if item.status in STATUS_FILLS:
            ws.cell(r, keys.index("status") + 1).fill = STATUS_FILLS[item.status]
        if item.price_change:
            ws.cell(r, keys.index("price_change") + 1).font = Font(color="C00000" if item.price_change > 0 else "2E7D32")
    for idx, (_, key, width) in enumerate(COLUMNS, start=1):
        ws.column_dimensions[get_column_letter(idx)].width = width
        if key in ("price", "old_price", "price_change"):
            for (cell,) in ws.iter_rows(min_row=2, min_col=idx, max_col=idx):
                cell.number_format = "#,##0"
    ws.freeze_panes = "D2"
    ws.auto_filter.ref = ws.dimensions

    summary = wb.create_sheet("Зведення")
    summary.append(["Джерело", "Підбірка", "Сторінок", "Позицій", "Мін. ціна", "Сер. ціна", "Макс. ціна", "Немає в наявності", "Помилка"])
    for cell in summary[1]:
        cell.font = Font(bold=True, color="FFFFFF")
        cell.fill = HEADER_FILL
    for res in results:
        prices = [i.price for i in res.items if i.price is not None]
        summary.append([
            res.target.source,
            res.target.name,
            res.pages,
            len(res.items),
            min(prices) if prices else "",
            round(mean(prices)) if prices else "",
            max(prices) if prices else "",
            sum(1 for i in res.items if i.status == Status.OUT_OF_STOCK),
            res.error or "",
        ])
    for col, width in zip("ABCDEFGHI", (10, 28, 10, 10, 12, 12, 12, 18, 50)):
        summary.column_dimensions[col].width = width
    for row in summary.iter_rows(min_row=2, min_col=5, max_col=7):
        for cell in row:
            cell.number_format = "#,##0"
    wb.save(path)
    return path


def write_google_sheet(items: list[Item], spreadsheet_id: str, worksheet: str, credentials_file: str) -> None:
    """Повністю перезаписує аркуш свіжими даними. Потрібен сервісний акаунт Google."""
    try:
        import gspread
    except ImportError as exc:
        raise SystemExit("Для Google Таблиць встановіть: pip install gspread") from exc
    client = gspread.service_account(filename=credentials_file)
    sheet = client.open_by_key(spreadsheet_id)
    try:
        ws = sheet.worksheet(worksheet)
    except gspread.WorksheetNotFound:
        ws = sheet.add_worksheet(title=worksheet, rows=len(items) + 10, cols=len(COLUMNS))
    ws.clear()
    rows = [[c[0] for c in COLUMNS]] + [[str(v) if isinstance(v, bool) else v for v in _row(i)] for i in items]
    ws.update(rows, "A1", value_input_option="USER_ENTERED")
    ws.freeze(rows=1)
    log.info("Google Таблиця оновлена: %d рядків", len(items))


def export_all(items: list[Item], results: list[TargetResult], output_dir: Path, formats: list[str]) -> list[Path]:
    output_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y-%m-%d_%H-%M")
    written = []
    if "xlsx" in formats:
        written.append(write_xlsx(items, results, output_dir / f"prices_{stamp}.xlsx"))
    if "csv" in formats:
        written.append(write_csv(items, output_dir / f"prices_{stamp}.csv"))
    return written
