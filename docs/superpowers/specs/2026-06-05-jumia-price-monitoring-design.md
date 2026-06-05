# Jumia Competitor Price Monitoring — Design

**Date:** 2026-06-05
**Status:** Approved (pending implementation plan)
**Author:** brainstormed with Claude Code

## Summary

Add a daily web-scraping flow that monitors **Jumia Ghana** (`jumia.com.gh`)
for Morgan-brand products (the same brand ZokoMart sells) and stores a
**time-series of price/stock/rating snapshots** in a new **PostgreSQL**
database. This is competitive-intelligence monitoring — it does **not** feed
Odoo or WooCommerce.

This is the project's **fourth data flow**, independent of the three flows in
`CLAUDE.md`, and introduces the **first local database** in the project.

Scrape entry point: `https://www.jumia.com.gh/catalog/?q=morgan`

### Fields captured per product (from the requirement)

1. First product image on the **detail page** (stored as URL)
2. Product name
3. Current price **and** strikethrough (was) price
4. Stock
5. Ratings

## Decisions (settled during brainstorming)

| Decision | Choice | Rationale |
|---|---|---|
| Database | **PostgreSQL** | Reuses the box Odoo already runs on; handles concurrency/volume. |
| Storage model | **Daily snapshots (time series)** | Two tables: product master + per-day snapshots. Preserves history / price trends. |
| Crawl scope | **All paginated pages** of the `morgan` search | Most complete; must respect rate limits. |
| Detail pages | **Visit each product detail page** | Required: detail-page first image + stock live there. Listing only enumerates products. |
| Images | **Store image URL only** | Lightweight; images stay on Jumia CDN. No daily image downloads. |
| DB access | **SQLAlchemy 2.0 ORM + psycopg3** | Typed, readable, clean idempotent upserts, future-proof. Matches the project's pydantic-contract style. |
| Scheduling | **In-process APScheduler** daily cron | Consistent with the project's "scheduler triggers flows" design. System cron is an acceptable alternative. |
| Migrations | **`create_all` bootstrap, no Alembic yet** | YAGNI for the first simple schema; revisit when schema evolves. |

## Architecture

Follows the existing split:

- **`connectors/`** isolate *how* we talk to an external system (auth, transport,
  HTML parsing, selectors). A Jumia HTML change touches only `connectors/jumia.py`.
- **`sync/`** orchestrate *what* moves. The flow operates on internal pydantic
  models, never on raw HTML.
- **`models.py`** holds the internal contract (`JumiaProduct`).
- **`storage/`** is the new persistence layer (SQLAlchemy ORM + repository).

```
  Jumia GH ──scrape (httpx + BeautifulSoup)──► JumiaConnector
  (jumia.com.gh/catalog/?q=morgan)                  │  yields JumiaProduct
                                                    ▼
                                          sync/jumia_to_db.py  ──► JumiaRepository ──► PostgreSQL
                                          (upsert product + insert today's snapshot)
```

### File layout (new / changed)

```
src/zokomart_hub/
├── models.py                 # + JumiaProduct (pydantic scrape contract)
├── config.py                 # + database_url, jumia_base_url, jumia_search_query
├── connectors/
│   └── jumia.py              # NEW: JumiaConnector — all Jumia HTML knowledge
├── storage/                  # NEW package — first DB layer
│   ├── __init__.py
│   ├── database.py           # engine + session factory from settings
│   ├── tables.py             # SQLAlchemy ORM: JumiaProductRow, JumiaPriceSnapshotRow
│   └── jumia_repository.py   # JumiaRepository: upsert product + insert snapshot
├── sync/
│   └── jumia_to_db.py        # NEW: Flow — scrape → store
├── scheduler.py              # register daily jumia cron job
└── cli.py                    # + sync-jumia, init-db commands

config/settings.example.yaml  # + jumia knobs + jumia_to_db schedule
.env.example                  # + DATABASE_URL
tests/
├── fixtures/                 # saved Jumia HTML snapshots (search + detail)
├── test_jumia_parsing.py     # pure HTML -> model parsing
└── test_jumia_flow.py        # flow orchestration + idempotency + error isolation
```

## Data models

### Internal contract — `JumiaProduct` (pydantic, `models.py`)

| Field | Type | Notes |
|---|---|---|
| `sku` | `str` | Jumia product id/SKU (from URL or embedded data). **Upsert key.** |
| `name` | `str` | |
| `url` | `str` | Detail page URL |
| `image_url` | `str \| None` | First detail-page image |
| `price` | `Decimal` | Current price |
| `old_price` | `Decimal \| None` | Strikethrough / was price |
| `currency` | `str` | Default `"GHS"` |
| `stock_status` | `str \| None` | e.g. `"in stock"`, `"X units left"`, `"out of stock"` (text — always available) |
| `stock_quantity` | `int \| None` | Parsed integer when a number is shown |
| `rating` | `float \| None` | Star value, e.g. `4.3` |
| `rating_count` | `int \| None` | Number of reviews |
| `scraped_at` | `datetime` | When this row was scraped |

**Stock note:** Jumia usually shows availability text, not a precise integer.
We honestly model both: `stock_status` (text, always present) and
`stock_quantity` (integer, only when shown, e.g. "X items left" during promos).

### Database schema (PostgreSQL)

**`jumia_products`** — master, one row per product:

| Column | Type | Notes |
|---|---|---|
| `id` | serial PK | |
| `sku` | text **UNIQUE NOT NULL** | upsert key |
| `name` | text | |
| `url` | text | |
| `first_seen_at` | timestamptz | set on first insert |
| `last_seen_at` | timestamptz | updated each run |

**`jumia_price_snapshots`** — one row per product per day:

| Column | Type | Notes |
|---|---|---|
| `id` | serial PK | |
| `product_id` | int FK → `jumia_products.id` | |
| `scraped_date` | date | |
| `scraped_at` | timestamptz | |
| `name` | text | denormalized — name as seen that day |
| `image_url` | text null | |
| `price` | numeric | |
| `old_price` | numeric null | |
| `currency` | text | |
| `stock_status` | text null | |
| `stock_quantity` | int null | |
| `rating` | numeric null | |
| `rating_count` | int null | |
| | | **UNIQUE (product_id, scraped_date)** |

## Idempotency (safe to re-run)

- **Master:** `INSERT ... ON CONFLICT (sku) DO UPDATE` — refresh name/url/`last_seen_at`.
- **Snapshot:** `INSERT ... ON CONFLICT (product_id, scraped_date) DO UPDATE` —
  re-running on the same day overwrites that day's row (latest price wins),
  never duplicates.

## Connector — `JumiaConnector`

All Jumia selectors/parsing centralized in `connectors/jumia.py`.

- `iter_listing_products() -> Iterator[ListingRef]` — page through
  `/catalog/?q=morgan&page=N`; parse product cards into `(sku, url)`; stop when
  there is no next page or the page is empty (covers all pagination).
- `fetch_detail(url) -> JumiaProduct` — GET a detail page and parse the 5 fields.
  **Prefer JSON-LD** (`<script type="application/ld+json">`, which carries
  `name`, `image`, `offers.price`, `aggregateRating`, `availability`) as the most
  stable source; fall back to CSS selectors for strikethrough price / stock text.
- `fetch_all() -> Iterator[JumiaProduct]` — for each listing ref: sleep(delay),
  `fetch_detail`, yield. Per-product errors propagate to the flow (fail isolated).

**Technical route:** start with `httpx` + BeautifulSoup + `lxml` (already deps);
realistic User-Agent; configurable politeness delay; cache HTML to `data/` during
development. Escalate to Playwright (existing optional `browser` extra) only if
httpx cannot read the page. Whether Jumia is a JS SPA is determined empirically
per `CLAUDE.md`.

## Flow — `sync/jumia_to_db.py`

```text
run_jumia_to_db(settings, dry_run=False):
    connector = JumiaConnector(settings)
    with session() as s:
        repo = JumiaRepository(s)
        today = date.today()
        for product in connector.fetch_all():
            try:
                if not dry_run:
                    repo.upsert_product_and_snapshot(product, today)
                ok += 1
            except Exception:
                logger.exception("skip %s", product.sku)
                failed += 1
        logger.info("Jumia sync: %d ok, %d failed", ok, failed)
```

**Fail loud, fail isolated:**
- One bad product is logged and skipped; the run continues.
- If a **listing page** can't be fetched/parsed at all (can't enumerate), the run
  aborts loudly — that's not a recoverable per-product error.
- `dry_run` scrapes/computes but writes nothing (mirrors the existing `sync.dry_run` knob).

## Configuration

All config flows through `config.py` (no direct env/YAML reads elsewhere).

**`.env` / `Settings`:**
- `DATABASE_URL=postgresql+psycopg://user:pass@localhost:5432/zokomart_monitor` (secret)
- `jumia_base_url: str = "https://www.jumia.com.gh"`
- `jumia_search_query: str = "morgan"`

**`settings.yaml`:**
```yaml
schedules:
  jumia_to_db:
    enabled: true
    cron: "0 3 * * *"        # daily 03:00

jumia:
  max_pages: 0               # 0 = all pages
  request_delay_seconds: 1.5
  user_agent: "Mozilla/5.0 (...)"
```

## Scheduling & CLI

- **CLI** (`cli.py`):
  - `zokomart sync-jumia [--dry-run]` — run one full scrape+store (also what cron
    would call).
  - `zokomart init-db` — create tables via SQLAlchemy `create_all` (no Alembic yet).
- **`scheduler.py`** — implement APScheduler `BlockingScheduler` and register the
  `jumia_to_db` cron job from `settings.yaml`. Minimal and isolated; forward-
  compatible so Flow 1's job slots in later. (System cron / systemd-timer calling
  the CLI is an acceptable alternative.)

## Dependencies to add

- `sqlalchemy>=2.0`
- `psycopg[binary]>=3.1`

## Testing (TDD)

- **`test_jumia_parsing.py`** — save a real Jumia search-results page and a real
  product detail page as fixtures in `tests/fixtures/`; unit-test the pure parse
  functions (HTML → `JumiaProduct`, listing → refs). Covers the fragile selectors
  and JSON-LD extraction.
- **`test_jumia_flow.py`** — flow orchestration with a fake connector + fake
  repository: verify a snapshot is inserted per product, a same-day re-run upserts
  (no duplicate), one failing product is skipped while others are stored, and
  `dry_run` writes nothing.
- **Repository** — `ON CONFLICT` is PostgreSQL-specific. Flow tests use a fake
  repository so logic is covered without a live DB. The real SQL repository gets a
  light integration test that runs only when a test `DATABASE_URL` is set, so
  `uv run pytest` stays green without database infrastructure.

## Error handling & guardrails

- Per-product network/parse error → caught by the flow, logged, skipped, continue.
- Whole listing fetch fails → abort the run loudly.
- Be polite: configurable delay, realistic User-Agent, cache to `data/` in dev.
- Do not log the full `DATABASE_URL` (it contains a password). No PII is scraped.

## Out of scope (YAGNI)

- Feeding Jumia data into Odoo or WooCommerce.
- Downloading/hosting product images.
- Alembic migrations.
- Matching Jumia products to ZokoMart's own catalog (future analysis can join on
  brand/name if needed).
