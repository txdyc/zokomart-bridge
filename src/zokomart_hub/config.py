"""Central configuration loading.

All configuration enters the application here and nowhere else:

* Secrets come from the environment / ``.env`` via :class:`Settings`.
* Non-secret operational config comes from ``config/settings.yaml`` via
  :func:`load_settings_file`.

Other modules import :func:`get_settings` / :func:`load_settings_file`; they must
not read ``os.environ`` or open YAML files directly.
"""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Any

import yaml
from pydantic_settings import BaseSettings, SettingsConfigDict

PROJECT_ROOT = Path(__file__).resolve().parents[2]
SETTINGS_FILE = PROJECT_ROOT / "config" / "settings.yaml"


class Settings(BaseSettings):
    """Secrets and connection settings, loaded from environment / ``.env``."""

    model_config = SettingsConfigDict(
        env_file=PROJECT_ROOT / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # Odoo
    odoo_url: str = "http://localhost:8069"
    odoo_db: str = "zokomart"
    odoo_username: str = "admin"
    odoo_password: str = ""

    # WooCommerce
    woo_url: str = "https://zokomart.africa"
    woo_consumer_key: str = ""
    woo_consumer_secret: str = ""

    # Supplier
    supplier_base_url: str = "https://morgan.dzncm.com"
    supplier_price_path: str = "/price24231/"
    supplier_username: str = ""
    supplier_password: str = ""

    # Local price-monitoring database (PostgreSQL)
    database_url: str = ""  # e.g. postgresql+psycopg://user:pass@localhost:5432/zokomart_monitor

    # Jumia (competitor price monitoring)
    jumia_base_url: str = "https://www.jumia.com.gh"
    jumia_search_query: str = "morgan"

    # App
    log_level: str = "INFO"


@lru_cache
def get_settings() -> Settings:
    """Return the cached :class:`Settings` instance."""
    return Settings()


def load_settings_file(path: Path | None = None) -> dict[str, Any]:
    """Load the non-secret YAML settings file.

    Returns an empty dict if the file does not exist (e.g. before it has been
    copied from ``settings.example.yaml``).
    """
    path = path or SETTINGS_FILE
    if not path.exists():
        return {}
    with path.open(encoding="utf-8") as fh:
        return yaml.safe_load(fh) or {}
