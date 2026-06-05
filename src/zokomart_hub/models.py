"""Internal data models — the contracts between connectors and sync flows.

Connectors translate external payloads (scraped HTML, Odoo records, Woo JSON)
*into* these models. Sync flows operate only on these models, never on raw
external data. Keep them minimal; extend as real fields are discovered.
"""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel


class SupplierProduct(BaseModel):
    """A product/price row scraped from the supplier procurement system."""

    sku: str                      # stable supplier identifier (upsert key)
    name: str
    price: Decimal
    currency: str = "USD"
    stock: int | None = None
    url: str | None = None
    raw: dict | None = None       # original parsed fields, for debugging


class OdooProduct(BaseModel):
    """A product as represented in Odoo (product.template / product.product)."""

    odoo_id: int | None = None    # None when not yet created in Odoo
    default_code: str             # maps to supplier SKU
    name: str
    list_price: Decimal | None = None
    standard_price: Decimal | None = None  # cost from supplier
    sellable: bool = False        # gates whether it should reach WooCommerce


class WooProduct(BaseModel):
    """A product as represented in the WooCommerce storefront."""

    woo_id: int | None = None     # None when not yet published
    sku: str
    name: str
    regular_price: Decimal
    stock_quantity: int | None = None
    status: str = "publish"


class JumiaProduct(BaseModel):
    """A product scraped from Jumia Ghana (competitor price monitoring)."""

    sku: str                          # Jumia product id/SKU — upsert key
    name: str
    url: str
    image_url: str | None = None      # first detail-page image (URL only)
    price: Decimal                    # current selling price
    old_price: Decimal | None = None  # strikethrough / was-price
    currency: str = "GHS"
    stock_status: str | None = None   # e.g. "in stock", "few units left"
    stock_quantity: int | None = None # parsed integer when shown
    rating: float | None = None       # star value, e.g. 4.3
    rating_count: int | None = None   # number of reviews
    scraped_at: datetime
