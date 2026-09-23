from __future__ import annotations

import importlib.util
from pathlib import Path

SCRIPT = Path(__file__).parents[1] / "scripts" / "discover_frontier_market_context.py"
SPEC = importlib.util.spec_from_file_location("discover_frontier_market_context", SCRIPT)
assert SPEC and SPEC.loader
market_context = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(market_context)


def test_market_mapping_uses_direct_product_taxonomy_when_available() -> None:
    assert market_context.market_mapping("Roborock Saros Z70") == ("robotic vacuum cleaner", "direct")


def test_market_mapping_labels_broad_categories_as_adjacent() -> None:
    assert market_context.market_mapping("Philips Hue") == ("smart home", "adjacent")


def test_market_mapping_preserves_unresolved_without_guessing() -> None:
    assert market_context.market_mapping("Unknown Prototype 0") == (None, "unresolved")


def test_original_url_unwraps_yahoo_result_redirect() -> None:
    url = (
        "https://r.search.yahoo.com/abc/RU=https%3a%2f%2fexample.com%2fmarket-report%2fvalue/RK=2/RS=token"
    )

    assert market_context.original_url(url) == "https://example.com/market-report/value"


def test_market_mapping_follows_official_product_type() -> None:
    assert market_context.market_mapping("Dyson Spot+Scrub") == ("robotic vacuum cleaner", "direct")
    assert market_context.market_mapping("Kärcher SC 2 EasyFix") == ("steam cleaner", "direct")
    assert market_context.market_mapping("Amazon Echo Show 8") == ("smart speaker", "adjacent")


def test_market_links_reads_organic_anchors_from_raw_search_html() -> None:
    html = (
        '<a class="x" data-matarget="algo" target="_blank" '
        'href="https://www.example-research.com/steam-cleaner-market?a=1&amp;b=2">Steam</a>'
        '<a data-matarget="ad" href="https://ads.example.com/steam-cleaner">Ad</a>'
        '<a href="https://www.yahoo.com/news">News</a>'
    )

    assert market_context.market_links(html) == (
        ("www.example-research.com", "https://www.example-research.com/steam-cleaner-market?a=1&b=2"),
    )
