"""SQLAlchemy ORM tables for Jumia competitor price monitoring.

Two tables:
* ``jumia_products`` — master, one row per product (dedupe by Jumia SKU).
* ``jumia_price_snapshots`` — one row per product per day (the time series).
"""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import (
    ForeignKey,
    Numeric,
    String,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


class Base(DeclarativeBase):
    pass


class JumiaProductRow(Base):
    __tablename__ = "jumia_products"

    id: Mapped[int] = mapped_column(primary_key=True)
    sku: Mapped[str] = mapped_column(String, unique=True, index=True)
    name: Mapped[str] = mapped_column(String)
    url: Mapped[str] = mapped_column(String)
    first_seen_at: Mapped[datetime] = mapped_column(server_default=func.now())
    # Refreshed explicitly by the repository (single source = DB clock); see jumia_repository.
    last_seen_at: Mapped[datetime] = mapped_column(server_default=func.now())

    snapshots: Mapped[list[JumiaPriceSnapshotRow]] = relationship(back_populates="product")


class JumiaPriceSnapshotRow(Base):
    __tablename__ = "jumia_price_snapshots"
    __table_args__ = (
        UniqueConstraint("product_id", "scraped_date", name="uq_snapshot_product_date"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    product_id: Mapped[int] = mapped_column(ForeignKey("jumia_products.id"))
    scraped_date: Mapped[date] = mapped_column(index=True)
    scraped_at: Mapped[datetime] = mapped_column()
    name: Mapped[str] = mapped_column(String)
    image_url: Mapped[str | None] = mapped_column(String, nullable=True)
    price: Mapped[Decimal] = mapped_column(Numeric(12, 2))
    old_price: Mapped[Decimal | None] = mapped_column(Numeric(12, 2), nullable=True)
    currency: Mapped[str] = mapped_column(String, default="GHS")
    stock_status: Mapped[str | None] = mapped_column(String, nullable=True)
    stock_quantity: Mapped[int | None] = mapped_column(nullable=True)
    rating: Mapped[float | None] = mapped_column(nullable=True)
    rating_count: Mapped[int | None] = mapped_column(nullable=True)

    product: Mapped[JumiaProductRow] = relationship(back_populates="snapshots")
