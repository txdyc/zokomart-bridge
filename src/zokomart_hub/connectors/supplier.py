"""Supplier procurement-system connector (web scraping).

The supplier (``morgan.dzncm.com``) has no public API: the connector logs in and
parses HTML. Whether the page is server-rendered or a JS SPA is determined
empirically — start with ``httpx`` + BeautifulSoup and escalate to Playwright
(optional ``browser`` extra) only if necessary.

Keep ALL HTML selectors centralized here so a site change touches one file.
Be polite: respect the configured request delay and cache responses to ``data/``
during development.

Stub only: implementation lands with Flow 1 (Supplier -> Odoo).
"""

from __future__ import annotations

from zokomart_hub.config import Settings
from zokomart_hub.models import SupplierProduct


class SupplierConnector:
    """Authenticates against the supplier site and scrapes the price/catalog list."""

    def __init__(self, settings: Settings) -> None:
        self._settings = settings
        self._authenticated = False

    def login(self) -> None:
        """Establish an authenticated session against the supplier site."""
        raise NotImplementedError

    def fetch_products(self) -> list[SupplierProduct]:
        """Scrape the price list and return parsed :class:`SupplierProduct` rows."""
        raise NotImplementedError
