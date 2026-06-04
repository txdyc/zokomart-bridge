"""Smoke tests — verify the package imports and the basic contracts hold.

These run without any external system configured.
"""

from decimal import Decimal

from zokomart_hub import __version__
from zokomart_hub.config import Settings
from zokomart_hub.models import OdooProduct, SupplierProduct, WooProduct


def test_version_is_set():
    assert __version__


def test_settings_have_defaults():
    # Settings should instantiate without a real .env present.
    s = Settings(_env_file=None)
    assert s.supplier_base_url.startswith("https://")
    assert s.odoo_url


def test_models_roundtrip():
    sp = SupplierProduct(sku="ABC-1", name="Blender", price=Decimal("19.99"))
    op = OdooProduct(default_code=sp.sku, name=sp.name, standard_price=sp.price)
    wp = WooProduct(sku=sp.sku, name=sp.name, regular_price=Decimal("29.99"))
    assert op.default_code == wp.sku == "ABC-1"
