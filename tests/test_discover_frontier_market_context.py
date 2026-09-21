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
