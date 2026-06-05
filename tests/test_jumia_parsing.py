"""Tests for the Jumia connector's pure parsing functions and model."""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal

from zokomart_hub.models import JumiaProduct


def test_jumia_product_minimal_construction():
    p = JumiaProduct(
        sku="MO123",
        name="Morgan Blender",
        url="https://www.jumia.com.gh/morgan-blender-MO123.html",
        price=Decimal("450.00"),
        scraped_at=datetime(2026, 6, 5, 3, 0, 0),
    )
    assert p.sku == "MO123"
    assert p.currency == "GHS"
    assert p.old_price is None
    assert p.stock_quantity is None
    assert p.rating is None


def test_settings_have_jumia_defaults():
    from zokomart_hub.config import Settings

    s = Settings(_env_file=None)
    assert s.jumia_base_url == "https://www.jumia.com.gh"
    assert s.jumia_search_query == "morgan"
    assert s.database_url == ""
