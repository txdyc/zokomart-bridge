"""Long-running scheduler — the service entry point.

Runs under systemd on the Odoo server (see ``scripts/zokomart-hub.service``).
Reads schedules from ``config/settings.yaml`` and registers sync flows on
APScheduler. Currently registers the daily Jumia price-monitoring job; Flow 1's
job slots in here later.
"""

from __future__ import annotations

from typing import Any

from apscheduler.schedulers.blocking import BlockingScheduler
from apscheduler.triggers.cron import CronTrigger
from loguru import logger

from zokomart_hub.config import get_settings, load_settings_file


def _run_jumia_job() -> None:
    from zokomart_hub.sync.jumia_to_db import run_from_config

    run_from_config(get_settings())


def build_scheduler(file_config: dict[str, Any]) -> BlockingScheduler:
    """Build a scheduler with jobs registered from ``file_config['schedules']``."""
    scheduler = BlockingScheduler()
    schedules = file_config.get("schedules", {})

    jumia = schedules.get("jumia_to_db", {})
    if jumia.get("enabled"):
        scheduler.add_job(
            _run_jumia_job,
            trigger=CronTrigger.from_crontab(jumia.get("cron", "0 3 * * *")),
            id="jumia_to_db",
            replace_existing=True,
        )
        logger.info("Registered jumia_to_db job (cron {})", jumia.get("cron"))

    return scheduler


def main() -> None:
    """Start the blocking scheduler."""
    settings = get_settings()
    file_config = load_settings_file()
    logger.remove()
    logger.add(lambda m: print(m, end=""), level=settings.log_level)
    logger.info("ZokoMart Hub scheduler starting (log level {})", settings.log_level)

    scheduler = build_scheduler(file_config)
    if not scheduler.get_jobs():
        logger.warning("No enabled jobs found in settings.yaml; nothing to schedule.")
        return
    scheduler.start()


if __name__ == "__main__":
    main()
