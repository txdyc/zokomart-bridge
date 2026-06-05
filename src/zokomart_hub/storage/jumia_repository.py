"""Persist scraped Jumia products into the master + snapshot tables.

Idempotent: products upsert by ``sku``; snapshots upsert by
``(product_id, scraped_date)`` so re-running on the same day overwrites that
day's row instead of duplicating it.
"""

from __future__ import annotations

from datetime import date, datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from zokomart_hub.models import JumiaProduct
from zokomart_hub.storage.tables import JumiaPriceSnapshotRow, JumiaProductRow


class JumiaRepository:
    """Writes :class:`JumiaProduct` rows into PostgreSQL."""

    def __init__(self, session: Session) -> None:
        self._s = session

    def upsert_product_and_snapshot(
        self, product: JumiaProduct, day: date
    ) -> None:
        """Upsert the product master row and insert/update today's snapshot."""
        row = self._s.scalar(
            select(JumiaProductRow).where(JumiaProductRow.sku == product.sku)
        )
        if row is None:
            row = JumiaProductRow(
                sku=product.sku, name=product.name, url=product.url
            )
            self._s.add(row)
            self._s.flush()  # assign row.id
        else:
            row.name = product.name
            row.url = product.url
            row.last_seen_at = datetime.now()

        snap = self._s.scalar(
            select(JumiaPriceSnapshotRow).where(
                JumiaPriceSnapshotRow.product_id == row.id,
                JumiaPriceSnapshotRow.scraped_date == day,
            )
        )
        if snap is None:
            snap = JumiaPriceSnapshotRow(product_id=row.id, scraped_date=day)
            self._s.add(snap)

        snap.scraped_at = product.scraped_at
        snap.name = product.name
        snap.image_url = product.image_url
        snap.price = product.price
        snap.old_price = product.old_price
        snap.currency = product.currency
        snap.stock_status = product.stock_status
        snap.stock_quantity = product.stock_quantity
        snap.rating = product.rating
        snap.rating_count = product.rating_count
