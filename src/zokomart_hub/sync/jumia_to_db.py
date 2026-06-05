"""Flow: scrape Jumia → store snapshots in PostgreSQL.

Fail loud, fail isolated: one bad product is logged and skipped; the run
continues. A failure to enumerate listings (raised from the connector) aborts
the run loudly.
"""

from __future__ import annotations

from datetime import date

from loguru import logger

from zokomart_hub.config import Settings, load_settings_file


def run_jumia_to_db(connector, repo, *, dry_run: bool = False) -> dict[str, int]:
    """Drive a single scrape→store pass. Returns ``{"ok": N, "failed": M}``.

    ``connector`` must expose ``fetch_all()`` yielding ``JumiaProduct``.
    ``repo`` must expose ``upsert_product_and_snapshot(product, day)``.
    """
    today = date.today()
    ok = 0
    failed = 0
    for product in connector.fetch_all():
        try:
            if not dry_run:
                repo.upsert_product_and_snapshot(product, today)
            ok += 1
        except Exception:
            logger.exception("Skipping Jumia product {}", product.sku)
            failed += 1
    logger.info("Jumia sync complete: {} ok, {} failed", ok, failed)
    return {"ok": ok, "failed": failed}


def run_from_config(settings: Settings, *, dry_run: bool = False) -> dict[str, int]:
    """Wire real connector + repository from configuration and run the flow."""
    from zokomart_hub.connectors.jumia import JumiaConnector
    from zokomart_hub.storage.database import session_scope
    from zokomart_hub.storage.jumia_repository import JumiaRepository

    file_config = load_settings_file()
    knobs = file_config.get("jumia", {})

    connector = JumiaConnector(
        base_url=settings.jumia_base_url,
        search_query=settings.jumia_search_query,
        max_pages=int(knobs.get("max_pages", 0)),
        request_delay=float(knobs.get("request_delay_seconds", 1.5)),
        user_agent=knobs.get("user_agent") or "Mozilla/5.0 (compatible; ZokoMartHub/1.0)",
    )
    with connector:  # closes the httpx client on every exit path
        if dry_run:

            class _NullRepo:
                def upsert_product_and_snapshot(self, product, day):  # noqa: D401
                    pass

            return run_jumia_to_db(connector, _NullRepo(), dry_run=True)
        with session_scope(settings.database_url) as session:
            repo = JumiaRepository(session)
            return run_jumia_to_db(connector, repo, dry_run=False)
