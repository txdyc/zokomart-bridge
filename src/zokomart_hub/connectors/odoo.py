"""Odoo 19 connector (JSON-RPC).

A thin wrapper over Odoo's ``/jsonrpc`` endpoint — no heavy ORM dependency.
Responsible for authentication and for translating between Odoo records and the
internal :class:`~zokomart_hub.models.OdooProduct` model.

Stub only: methods define the intended interface; implementation lands with
Flow 1 (Supplier -> Odoo).
"""

from __future__ import annotations

from zokomart_hub.config import Settings
from zokomart_hub.models import OdooProduct


class OdooConnector:
    """Client for reading and writing Odoo product/procurement data via JSON-RPC."""

    def __init__(self, settings: Settings) -> None:
        self._settings = settings
        self._uid: int | None = None

    def authenticate(self) -> int:
        """Log in and cache the Odoo user id. Returns the uid."""
        raise NotImplementedError

    def find_product_by_code(self, default_code: str) -> OdooProduct | None:
        """Look up a product by its ``default_code`` (supplier SKU)."""
        raise NotImplementedError

    def upsert_product(self, product: OdooProduct) -> OdooProduct:
        """Create or update a product in Odoo. Idempotent on ``default_code``."""
        raise NotImplementedError

    def list_sellable_products(self) -> list[OdooProduct]:
        """Return products flagged sellable — the input to Flow 3 (Odoo -> Woo)."""
        raise NotImplementedError
