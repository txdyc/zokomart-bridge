"""Flow orchestration tests — no network, no database (fakes for both)."""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal

from zokomart_hub.models import JumiaProduct
from zokomart_hub.sync.jumia_to_db import run_jumia_to_db


def _p(sku: str) -> JumiaProduct:
    return JumiaProduct(
        sku=sku,
        name=f"Morgan {sku}",
        url=f"https://www.jumia.com.gh/{sku}.html",
        price=Decimal("100.00"),
        scraped_at=datetime(2026, 6, 5, 3, 0, 0),
    )


class FakeConnector:
    def __init__(self, products):
        self._products = products

    def fetch_all(self):
        yield from self._products

    def close(self):
        pass


class FakeRepo:
    def __init__(self):
        self.saved = []

    def upsert_product_and_snapshot(self, product, day):
        if product.sku == "BAD":
            raise ValueError("boom")
        self.saved.append((product.sku, day))


def test_flow_stores_every_product():
    repo = FakeRepo()
    conn = FakeConnector([_p("MO1"), _p("MO2")])
    result = run_jumia_to_db(connector=conn, repo=repo)
    assert result == {"ok": 2, "failed": 0}
    assert {s for s, _ in repo.saved} == {"MO1", "MO2"}


def test_flow_isolates_a_failing_product():
    repo = FakeRepo()
    conn = FakeConnector([_p("MO1"), _p("BAD"), _p("MO2")])
    result = run_jumia_to_db(connector=conn, repo=repo)
    assert result == {"ok": 2, "failed": 1}
    assert {s for s, _ in repo.saved} == {"MO1", "MO2"}


def test_flow_dry_run_writes_nothing():
    repo = FakeRepo()
    conn = FakeConnector([_p("MO1"), _p("MO2")])
    result = run_jumia_to_db(connector=conn, repo=repo, dry_run=True)
    assert result == {"ok": 2, "failed": 0}
    assert repo.saved == []
