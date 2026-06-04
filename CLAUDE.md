# CLAUDE.md

Guidance for Claude Code (and human developers) when working in this repository.

## What this project is

**ZokoMart Integration Hub** — a Python integration service ("the Hub") for ZokoMart,
an e-commerce company in Ghana, West Africa selling home appliances and household goods.

The Hub brokers data between three independent systems that otherwise do not talk to
each other:

| # | System | Role | How we talk to it |
|---|--------|------|-------------------|
| 1 | **Odoo 19 Community** | Lightweight ERP — source of truth for products & procurement | JSON-RPC |
| 2 | **WooCommerce storefront** (WordPress + WooCommerce + WoodMart, `zokomart.africa`) | Public online store | WooCommerce REST API |
| 3 | **Supplier procurement system** (`morgan.dzncm.com/price24231/`) | Upstream supplier catalog & prices | **Web scraping** (login-gated, no public API) |

## What the Hub does — three flows

Built **incrementally, in this order**. Treat each as its own spec → plan → implementation cycle.

1. **Supplier → Odoo** (`sync/supplier_to_odoo.py`)
   Scrape the supplier catalog/prices on a schedule and upsert them into Odoo as
   products and supplier price information. *This is the first flow to build.*

2. **Procurement in Odoo** (native)
   Purchasing happens **inside Odoo's own UI** (purchase orders). The Hub does not
   replace Odoo here — at most it assists (e.g. surfacing supplier data). Do not build
   a parallel procurement system.

3. **Odoo → WooCommerce** (`sync/odoo_to_woo.py`)
   When products are purchased / marked sellable in Odoo, publish or update them on the
   storefront.

```
  Supplier site ──scrape──►┐
  (morgan.dzncm.com)       │
                           ▼
                    ┌──────────────┐        ┌──────────┐
                    │ ZokoMart Hub │◄──RPC──►│  Odoo 19 │  (procurement happens here)
                    │  (Python)    │        └──────────┘
                    └──────────────┘
                           │
                           └──REST──► WooCommerce (zokomart.africa)
```

## Architecture principles

- **Connectors vs. flows.** `connectors/` isolate *how* we talk to each external system
  (auth, transport, parsing). `sync/` orchestrate *what* moves between them. A change to
  the supplier's HTML should only touch `connectors/supplier.py`, never the Woo code.
- **Internal models are the contract.** Connectors translate external data into the
  pydantic models in `models.py`. Sync flows operate on those models, not on raw
  external payloads.
- **Idempotent syncs.** Every sync must be safe to re-run. Upsert by a stable external
  key (supplier SKU, Odoo product id, Woo product id); never blindly create duplicates.
- **Fail loud, fail isolated.** One bad product should be logged and skipped, not abort
  the whole run.

## Project layout

```
ZokoMart.africa/
├── CLAUDE.md                     # this file
├── README.md
├── pyproject.toml                # deps + tooling (managed with uv)
├── .env.example                  # secret templates — copy to .env, never commit .env
├── config/settings.example.yaml  # non-secret config (schedules, field mappings)
├── src/zokomart_hub/
│   ├── config.py                 # load .env (pydantic-settings) + settings.yaml
│   ├── models.py                 # internal pydantic data models (the contracts)
│   ├── connectors/
│   │   ├── odoo.py               # Odoo JSON-RPC client
│   │   ├── supplier.py           # supplier login + scrape + parse
│   │   └── woocommerce.py        # WooCommerce REST client
│   ├── sync/
│   │   ├── supplier_to_odoo.py   # Flow 1
│   │   └── odoo_to_woo.py        # Flow 3
│   ├── scheduler.py              # APScheduler entry point (the long-running service)
│   └── cli.py                    # manual/one-off commands (typer)
├── tests/
├── data/                         # local cache / HTML snapshots (gitignored)
├── logs/                         # (gitignored)
└── scripts/                      # systemd unit + deploy helpers
```

## Development

This project uses **[uv](https://docs.astral.sh/uv/)** for dependency and environment management.

```bash
uv sync                 # create venv + install deps from pyproject.toml
uv run zokomart --help  # run the CLI (entry point: zokomart_hub.cli)
uv run pytest           # run tests
uv run ruff check .     # lint
uv run ruff format .    # format
```

If `uv` is unavailable, a standard `python -m venv .venv` + `pip install -e .` also works.

### Configuration

- **Secrets** (credentials, API keys) live in `.env` — copy from `.env.example`.
  `.env` is gitignored and must never be committed.
- **Non-secret config** (sync schedules, field mappings, batch sizes) lives in
  `config/settings.yaml` — copy from `config/settings.example.yaml`.
- All config is loaded through `config.py`; do not read env vars or YAML directly
  elsewhere.

## Deployment

The Hub runs **on the same server as Odoo** as a long-running `systemd` service
(`scripts/zokomart-hub.service`). The scheduler triggers sync flows on configured
intervals. One-off / manual syncs are run via the CLI.

## Conventions & guardrails

- **Python 3.11+**, fully type-hinted. Validate external data through pydantic models.
- **Never commit secrets.** Real `.env`, `config/settings.yaml`, scraped data dumps, and
  logs are all gitignored.
- **Supplier scraping is fragile and login-gated.** Be polite: respect rate limits, cache
  responses to `data/` during development, and keep selectors centralized in
  `connectors/supplier.py`. Whether the page is server-rendered or a JS SPA is determined
  empirically — escalate to Playwright only if `httpx` + BeautifulSoup cannot read it.
- **Do not log credentials or full customer/PII payloads.**
- Prefer small, focused modules. If a connector or sync file grows large, split it.

## Status

Project is in **initial scaffolding** state: package skeleton and interface stubs exist,
but no live integration logic yet. Flow 1 (Supplier → Odoo) is the next thing to build.
