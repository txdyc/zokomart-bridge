"""Flow 3: Odoo -> WooCommerce.

Publish/update sellable products from Odoo onto the WooCommerce storefront.
Idempotent on SKU. Enabled once Flow 1 is stable.

Stub only.
"""

from __future__ import annotations

from zokomart_hub.connectors.odoo import OdooConnector
from zokomart_hub.connectors.woocommerce import WooCommerceConnector


def run(odoo: OdooConnector, woo: WooCommerceConnector, *, dry_run: bool = False) -> None:
    """Push sellable Odoo products to WooCommerce.

    Args:
        odoo: authenticated Odoo connector.
        woo: WooCommerce connector.
        dry_run: when True, compute changes but do not write to the storefront.
    """
    raise NotImplementedError
