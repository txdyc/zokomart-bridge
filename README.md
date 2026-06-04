# ZokoMart Integration Hub

Integration middleware for **ZokoMart** (Ghana e-commerce: home appliances & household goods).

It connects three systems:

- **Odoo 19 Community** — ERP / source of truth (JSON-RPC)
- **WooCommerce storefront** — `zokomart.africa` (REST API)
- **Supplier procurement system** — `morgan.dzncm.com` (web scraping, login-gated)

## Flows

1. **Supplier → Odoo** — scrape supplier catalog/prices, sync into Odoo. *(first to build)*
2. **Procurement** — handled natively in Odoo.
3. **Odoo → WooCommerce** — publish purchased/sellable products to the storefront.

## Quick start

```bash
uv sync                              # install dependencies
cp .env.example .env                 # fill in credentials
cp config/settings.example.yaml config/settings.yaml
uv run zokomart --help               # explore the CLI
uv run pytest                        # run tests
```

## Documentation

See [CLAUDE.md](CLAUDE.md) for architecture, layout, conventions, and deployment.
Specs and implementation plans live under `docs/superpowers/specs/`.

## License

Proprietary — © ZokoMart. All rights reserved.
