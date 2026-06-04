"""WooCommerce storefront connector (REST API).

Wraps the official ``woocommerce`` client. Translates between WooCommerce product
JSON and the internal :class:`~zokomart_hub.models.WooProduct` model.

Stub only: implementation lands with Flow 3 (Odoo -> Woo).
"""

from __future__ import annotations

from zokomart_hub.config import Settings
from zokomart_hub.models import WooProduct


class WooCommerceConnector:
    """Client for publishing and updating products on the WooCommerce store."""

    def __init__(self, settings: Settings) -> None:
        self._settings = settings

    def find_product_by_sku(self, sku: str) -> WooProduct | None:
        """Look up a storefront product by SKU."""
        raise NotImplementedError

    def upsert_product(self, product: WooProduct) -> WooProduct:
        """Create or update a product on the storefront. Idempotent on SKU."""
        raise NotImplementedError
