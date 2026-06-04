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


if __name__ == "__main__":
    app()
