"""Integration test for JumiaRepository — requires a real PostgreSQL.

Set TEST_DATABASE_URL (e.g. postgresql+psycopg://user:pass@localhost/zokomart_test)
to run. Skipped otherwise so the default suite needs no database.
"""

from __future__ import annotations

import os
from datetime import date, datetime
from decimal import Decimal

import pytest

from zokomart_hub.models import JumiaProduct

TEST_DB = os.environ.get("TEST_DATABASE_URL")
pytestmark = pytest.mark.skipif(not TEST_DB, reason="TEST_DATABASE_URL not set")


def _product(sku: str, price: str) -> JumiaProduct:
    return JumiaProduct(
        sku=sku,
        name=f"Morgan {sku}",
        url=f"https://www.jumia.com.gh/{sku}.html",
        image_url="https://gh.jumia.is/x.jpg",
        price=Decimal(price),
        old_price=Decimal("600.00"),
        stock_status="in stock",
        rating=4.5,
        rating_count=10,
        scraped_at=datetime(2026, 6, 5, 3, 0, 0),
    )


@pytest.fixture
def repo_factory():
    from zokomart_hub.storage.database import get_engine, init_db
    from zokomart_hub.storage.tables import Base

    init_db(TEST_DB)
    yield
    # clean up tables after the test
    Base.metadata.drop_all(get_engine(TEST_DB))
    Base.metadata.create_all(get_engine(TEST_DB))


def test_upsert_is_idempotent_per_day(repo_factory):
    from zokomart_hub.storage.database import session_scope
    from zokomart_hub.storage.jumia_repository import JumiaRepository
    from zokomart_hub.storage.tables import (
        JumiaPriceSnapshotRow,
        JumiaProductRow,
    )

    day = date(2026, 6, 5)

    # First run
    with session_scope(TEST_DB) as s:
        JumiaRepository(s).upsert_product_and_snapshot(_product("MO1", "450.00"), day)

    # Same day, price changed → should UPDATE the snapshot, not duplicate
    with session_scope(TEST_DB) as s:
        JumiaRepository(s).upsert_product_and_snapshot(_product("MO1", "475.00"), day)

    with session_scope(TEST_DB) as s:
        assert s.query(JumiaProductRow).count() == 1
        snaps = s.query(JumiaPriceSnapshotRow).all()
        assert len(snaps) == 1
        assert snaps[0].price == Decimal("475.00")
