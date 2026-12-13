import pytest

from mpparser.models import Status
from mpparser.parsers import olx, rozetka
from mpparser.parsers.common import parse_price

ROZETKA_URL = "https://rozetka.com.ua/ua/notebooks/c80004/top-sales=true/"
OLX_URL = "https://www.olx.ua/uk/elektronika/q-iphone-13/"


@pytest.mark.parametrize(
    "text, expected",
    [
        ("42 999₴", (42999.0, "UAH")),
        ("58 999₴", (58999.0, "UAH")),
        ("408 459.40 грн.", (408459.4, "UAH")),
        ("450 $", (450.0, "USD")),
        ("+429 бонусних ₴", (None, None)),
        ("Договірна", (None, None)),
        ("", (None, None)),
    ],
)
def test_parse_price(text, expected):
    assert parse_price(text) == expected


def test_rozetka_listing(fixture_text):
    items = rozetka.parse_listing(fixture_text("rozetka_page1.html"), ROZETKA_URL, "Ноутбуки")
    assert [i.item_id for i in items] == ["622282709", "588470236", "620012600"]

    asus, lenovo, acer = items
    assert asus.price == 42999 and asus.old_price == 58999
    assert asus.discount_percent == 27.1
    assert asus.status == Status.IN_STOCK
    assert asus.title.startswith("Ноутбук ASUS Vivobook S16")
    assert "Безкоштовна доставка" not in asus.title
    assert asus.url == "https://rozetka.com.ua/ua/asus-90nb1672-m00dr0/p622282709/"

    assert lenovo.title == "Ноутбук Lenovo IdeaPad Slim 3 15AMN8 Arctic Grey"
    assert lenovo.price == 36999 and lenovo.old_price is None
    assert lenovo.status == Status.ENDING
    assert acer.status == Status.OUT_OF_STOCK


def test_rozetka_card_price_shown_in_button(fixture_text):
    items = rozetka.parse_listing(fixture_text("rozetka_page2.html"), ROZETKA_URL, "Ноутбуки")
    macbook = items[0]
    assert (macbook.old_price, macbook.price) == (78899, 73376)


@pytest.mark.parametrize(
    "base, page, expected",
    [
        ("https://rozetka.com.ua/ua/notebooks/c80004/", 1, "https://rozetka.com.ua/ua/notebooks/c80004/"),
        ("https://rozetka.com.ua/ua/notebooks/c80004/", 3, "https://rozetka.com.ua/ua/notebooks/c80004/page=3/"),
        (ROZETKA_URL, 2, "https://rozetka.com.ua/ua/notebooks/c80004/page=2;top-sales=true/"),
        ("https://rozetka.com.ua/ua/notebooks/c80004/page=5;producer=asus/", 2,
         "https://rozetka.com.ua/ua/notebooks/c80004/page=2;producer=asus/"),
    ],
)
def test_rozetka_page_url(base, page, expected):
    assert rozetka.page_url(base, page) == expected


def test_rozetka_page_url_rejects_non_category():
    with pytest.raises(ValueError):
        rozetka.page_url("https://rozetka.com.ua/ua/pages/about/", 2)


def test_olx_listing(fixture_text):
    items = olx.parse_listing(fixture_text("olx_page1.html"), OLX_URL, "iPhone 13")
    assert [i.item_id for i in items] == ["ZsOi0", "YDfcX", "XiKC6"]  # повтор ТОП-оголошення відкинуто

    first, second, exchange = items
    assert first.title == "iPhone 13 128GB Midnight"
    assert first.price == 14500 and first.negotiable
    assert first.location == "Харків, Слобідський" and first.posted == "12 грудня 2026 р."
    assert first.url == "https://www.olx.ua/d/uk/obyavlenie/iphone-13-128gb-midnight-IDZsOi0.html"
    assert (second.price, second.currency) == (450, "USD")
    assert second.posted == "Сьогодні о 07:03"
    assert exchange.price is None and exchange.status == Status.ACTIVE


def test_olx_listing_without_data_attributes(fixture_text):
    items = olx.parse_listing(fixture_text("olx_no_datacy.html"), OLX_URL, "Різне")
    assert [(i.title, i.price, i.location) for i in items] == [
        ("Zebra MC3300 термінал збору даних", 19999, "Тернопіль"),
        ("Земельна ділянка 15 соток", 408459.4, "Рогань"),
    ]


def test_olx_page_url():
    assert olx.page_url(OLX_URL, 1) == OLX_URL
    assert olx.page_url(OLX_URL, 2) == OLX_URL + "?page=2"
    assert olx.page_url(OLX_URL + "?search%5Border%5D=filter_float_price%3Aasc&page=4", 5).endswith("&page=5")
