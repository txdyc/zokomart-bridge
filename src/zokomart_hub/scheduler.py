"""Long-running scheduler — the service entry point.

Runs under systemd on the Odoo server (see ``scripts/zokomart-hub.service``).
Reads schedules from ``config/settings.yaml`` and triggers sync flows via
APScheduler.

Stub only: wires up configuration now; job registration lands with Flow 1.
"""

from __future__ import annotations

from loguru import logger

from zokomart_hub.config import get_settings, load_settings_file


def main() -> None:
    """Start the blocking scheduler."""
    settings = get_settings()
    file_config = load_settings_file()
    logger.remove()
    logger.add(lambda m: print(m, end=""), level=settings.log_level)
    logger.info("ZokoMart Hub scheduler starting (log level {})", settings.log_level)

    schedules = file_config.get("schedules", {})
    logger.info("Loaded {} schedule definitions", len(schedules))

    # TODO(flow-1): register supplier_to_odoo job from `schedules` and start
    # a BlockingScheduler. Until then this is a no-op placeholder.
    raise NotImplementedError("Scheduler jobs are registered when Flow 1 is implemented.")


if __name__ == "__main__":
    main()
