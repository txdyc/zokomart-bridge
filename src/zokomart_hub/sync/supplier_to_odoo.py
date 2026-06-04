"""Flow 1: Supplier -> Odoo.

Scrape the supplier catalog/prices and upsert them into Odoo. Idempotent on the
supplier SKU (``default_code`` in Odoo). One bad row is logged and skipped, not
fatal to the run.

Stub only — this is the first flow to implement.
"""

from __future__ import annotations

from zokomart_hub.connectors.odoo import OdooConnector
from zokomart_hub.connectors.supplier import SupplierConnector


def run(supplier: SupplierConnector, odoo: OdooConnector, *, dry_run: bool = False) -> None:
    """Scrape supplier products and upsert each into Odoo.

    Args:
        supplier: authenticated supplier connector.
        odoo: authenticated Odoo connector.
        dry_run: when True, compute changes but do not write to Odoo.
    """
    raise NotImplementedError
