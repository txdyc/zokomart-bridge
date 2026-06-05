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


def test_orm_tables_exist():
    from zokomart_hub.storage.tables import (
        Base,
        JumiaPriceSnapshotRow,
        JumiaProductRow,
    )

    assert JumiaProductRow.__tablename__ == "jumia_products"
    assert JumiaPriceSnapshotRow.__tablename__ == "jumia_price_snapshots"
    # snapshot has the (product_id, scraped_date) uniqueness for idempotency
    cols = {c.name for c in JumiaPriceSnapshotRow.__table__.columns}
    assert {"product_id", "scraped_date", "price", "rating"} <= cols
    assert "jumia_products" in Base.metadata.tables


def test_make_engine_and_session_with_sqlite(tmp_path):
    from zokomart_hub.storage.database import init_db, session_scope
    from zokomart_hub.storage.tables import JumiaProductRow

    url = f"sqlite+pysqlite:///{tmp_path / 'test.db'}"
    init_db(url)  # should create tables without error
    with session_scope(url) as s:
        s.add(JumiaProductRow(sku="X1", name="n", url="u"))
    with session_scope(url) as s:
        rows = s.query(JumiaProductRow).all()
        assert len(rows) == 1
        assert rows[0].sku == "X1"
