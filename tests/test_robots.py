from mpparser.robots import RobotsRules


def test_rozetka_rules(fixture_text):
    rules = RobotsRules.parse(fixture_text("rozetka_robots.txt"), "Mozilla/5.0")
    assert rules.allowed("https://rozetka.com.ua/ua/notebooks/c80004/")
    assert rules.allowed("https://rozetka.com.ua/ua/notebooks/c80004/page=2;top-sales=true/")
    assert not rules.allowed("https://rozetka.com.ua/ua/search/?text=asus")
    assert not rules.allowed("https://rozetka.com.ua/ua/notebooks/c80004/?sort=cheap")
    assert not rules.allowed("https://rozetka.com.ua/ua/notebooks/c80004/producer=asus,lenovo/")
    assert rules.allowed("https://rozetka.com.ua/ua/x/?utm_l=rz")  # довше Allow перемагає Disallow
    assert rules.crawl_delay is None


def test_specific_agent_group(fixture_text):
    text = fixture_text("rozetka_robots.txt")
    assert not RobotsRules.parse(text, "AhrefsBot/7.0").allowed("https://rozetka.com.ua/")
    epochal = RobotsRules.parse(text, "Epochal-Search")
    assert epochal.crawl_delay == 2.0
    assert epochal.allowed("https://rozetka.com.ua/ua/search/")


def test_dollar_anchor_and_empty_rules():
    rules = RobotsRules.parse("User-agent: *\nDisallow: /*.pdf$\nDisallow:\n")
    assert not rules.allowed("https://example.com/files/a.pdf")
    assert rules.allowed("https://example.com/files/a.pdf?download=1")
    assert RobotsRules.parse("").allowed("https://example.com/anything")
