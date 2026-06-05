"""Command-line interface for manual / one-off operations.

Exposed as the ``zokomart`` console script (see pyproject.toml). Use it to run a
single sync on demand, test a connector, or inspect config — without waiting for
the scheduler.

Flow commands are stubs until the corresponding flows are implemented.
"""

from __future__ import annotations

import typer

from zokomart_hub import __version__
from zokomart_hub.config import get_settings

app = typer.Typer(help="ZokoMart Integration Hub CLI")


@app.command()
def version() -> None:
    """Print the Hub version."""
    typer.echo(f"ZokoMart Integration Hub {__version__}")


@app.command()
def check_config() -> None:
    """Show which systems are configured (without revealing secrets)."""
    s = get_settings()
    typer.echo(f"Odoo URL:     {s.odoo_url} (db={s.odoo_db})")
    typer.echo(f"WooCommerce:  {s.woo_url}")
    typer.echo(f"Supplier:     {s.supplier_base_url}{s.supplier_price_path}")


@app.command()
def sync_supplier(dry_run: bool = typer.Option(False, help="Compute but do not write.")) -> None:
    """Run Flow 1 (Supplier -> Odoo) once. [not yet implemented]"""
    raise typer.Exit(code=typer.echo("Flow 1 is not implemented yet.") or 1)


@app.command()
def sync_woo(dry_run: bool = typer.Option(False, help="Compute but do not write.")) -> None:
    """Run Flow 3 (Odoo -> WooCommerce) once. [not yet implemented]"""
    raise typer.Exit(code=typer.echo("Flow 3 is not implemented yet.") or 1)


@app.command()
def init_db() -> None:
    """Create the local price-monitoring database tables."""
    from zokomart_hub.storage.database import init_db as _init

    s = get_settings()
    _init(s.database_url)
    typer.echo("Database tables created.")


@app.command()
def sync_jumia(dry_run: bool = typer.Option(False, help="Scrape but do not write.")) -> None:
    """Run the Jumia competitor price scrape once and store snapshots."""
    from zokomart_hub.sync.jumia_to_db import run_from_config

    s = get_settings()
    result = run_from_config(s, dry_run=dry_run)
    typer.echo(f"Jumia sync: {result['ok']} ok, {result['failed']} failed")


if __name__ == "__main__":
    app()
