# Jumia Price Monitoring Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Scrape Jumia Ghana daily for Morgan-brand products and store a time-series of price/stock/rating snapshots in PostgreSQL.

**Architecture:** A new `JumiaConnector` (httpx + BeautifulSoup, JSON-LD first) turns Jumia HTML into `JumiaProduct` pydantic models. A new `storage/` layer (SQLAlchemy 2.0 ORM + `JumiaRepository`) persists them into two PostgreSQL tables (product master + daily snapshots) with idempotent upserts. The `sync/jumia_to_db.py` flow orchestrates scrape → store with per-product error isolation. A CLI command and a daily APScheduler job drive it.

**Tech Stack:** Python 3.11+, httpx, BeautifulSoup4/lxml, pydantic 2, SQLAlchemy 2.0, psycopg3, APScheduler, typer, loguru, pytest.

Spec: `docs/superpowers/specs/2026-06-05-jumia-price-monitoring-design.md`

---

## File Structure

| File | Responsibility |
|---|---|
| `src/zokomart_hub/models.py` (modify) | Add `JumiaProduct` pydantic contract |
| `src/zokomart_hub/config.py` (modify) | Add `database_url`, `jumia_base_url`, `jumia_search_query` |
| `src/zokomart_hub/connectors/jumia.py` (create) | All Jumia HTML knowledge: listing pagination + detail parsing |
| `src/zokomart_hub/storage/__init__.py` (create) | Package marker |
| `src/zokomart_hub/storage/tables.py` (create) | SQLAlchemy ORM tables |
| `src/zokomart_hub/storage/database.py` (create) | Engine + session factory + `init_db` |
| `src/zokomart_hub/storage/jumia_repository.py` (create) | Upsert product + insert snapshot |
| `src/zokomart_hub/sync/jumia_to_db.py` (create) | Flow: scrape → store, error isolation |
| `src/zokomart_hub/scheduler.py` (modify) | Register daily `jumia_to_db` cron job |
| `src/zokomart_hub/cli.py` (modify) | `sync-jumia`, `init-db` commands |
| `config/settings.example.yaml` (modify) | `jumia` knobs + `jumia_to_db` schedule |
| `.env.example` (modify) | `DATABASE_URL` |
| `pyproject.toml` (modify) | Add `sqlalchemy`, `psycopg[binary]` |
| `tests/fixtures/jumia_listing.html` (create) | Authored search-results fixture |
| `tests/fixtures/jumia_detail.html` (create) | Authored detail-page fixture |
| `tests/test_jumia_parsing.py` (create) | Pure HTML → model parsing tests |
| `tests/test_jumia_flow.py` (create) | Flow orchestration / idempotency / isolation |
| `tests/test_jumia_repository.py` (create) | Repository integration test (skipped w/o DB) |

---

## Task 1: Add dependencies

**Files:**
- Modify: `pyproject.toml:8-19`

- [ ] **Step 1: Add the two runtime dependencies**

In `pyproject.toml`, inside the `dependencies = [ ... ]` list, add these two lines after the `typer` line:

```toml
    "sqlalchemy>=2.0",        # ORM for the local PostgreSQL price-monitoring DB
    "psycopg[binary]>=3.1",   # PostgreSQL driver (psycopg3)
```

- [ ] **Step 2: Sync the environment**

Run: `uv sync`
Expected: resolves and installs `sqlalchemy` and `psycopg`, exits 0.

- [ ] **Step 3: Commit**

```bash
git add pyproject.toml uv.lock
git commit -m "build: add sqlalchemy + psycopg for Jumia price-monitoring DB"
```

---

## Task 2: Add the `JumiaProduct` internal model

**Files:**
- Modify: `src/zokomart_hub/models.py`
- Test: `tests/test_jumia_parsing.py`

- [ ] **Step 1: Write the failing test**

Create `tests/test_jumia_parsing.py`:

```python
"""Tests for the Jumia connector's pure parsing functions and model."""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal

from zokomart_hub.models import JumiaProduct


def test_jumia_product_minimal_construction():
    p = JumiaProduct(
        sku="MO123",
        name="Morgan Blender",
        url="https://www.jumia.com.gh/morgan-blender-MO123.html",
        price=Decimal("450.00"),
        scraped_at=datetime(2026, 6, 5, 3, 0, 0),
    )
    assert p.sku == "MO123"
    assert p.currency == "GHS"
    assert p.old_price is None
    assert p.stock_quantity is None
    assert p.rating is None
```

- [ ] **Step 2: Run test to verify it fails**

Run: `uv run pytest tests/test_jumia_parsing.py::test_jumia_product_minimal_construction -v`
Expected: FAIL with `ImportError: cannot import name 'JumiaProduct'`.

- [ ] **Step 3: Add the model**

Append to `src/zokomart_hub/models.py` (the file already imports `Decimal` and `BaseModel`; add `datetime` import at the top with the other imports):

At the top, change the imports block to include `datetime`:

```python
from datetime import datetime
from decimal import Decimal
```

At the end of the file, add:

```python
class JumiaProduct(BaseModel):
    """A product scraped from Jumia Ghana (competitor price monitoring)."""

    sku: str                          # Jumia product id/SKU — upsert key
    name: str
    url: str
    image_url: str | None = None      # first detail-page image (URL only)
    price: Decimal                    # current selling price
    old_price: Decimal | None = None  # strikethrough / was-price
    currency: str = "GHS"
    stock_status: str | None = None   # e.g. "in stock", "few units left"
    stock_quantity: int | None = None # parsed integer when shown
    rating: float | None = None       # star value, e.g. 4.3
    rating_count: int | None = None   # number of reviews
    scraped_at: datetime
```

- [ ] **Step 4: Run test to verify it passes**

Run: `uv run pytest tests/test_jumia_parsing.py::test_jumia_product_minimal_construction -v`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add src/zokomart_hub/models.py tests/test_jumia_parsing.py
git commit -m "feat(models): add JumiaProduct scrape contract"
```

---

## Task 3: Add config fields

**Files:**
- Modify: `src/zokomart_hub/config.py:46-53`
- Modify: `.env.example`
- Modify: `config/settings.example.yaml`
- Test: `tests/test_jumia_parsing.py`

- [ ] **Step 1: Write the failing test**

Add to `tests/test_jumia_parsing.py`:

```python
def test_settings_have_jumia_defaults():
    from zokomart_hub.config import Settings

    s = Settings(_env_file=None)
    assert s.jumia_base_url == "https://www.jumia.com.gh"
    assert s.jumia_search_query == "morgan"
    assert s.database_url == ""
```

- [ ] **Step 2: Run test to verify it fails**

Run: `uv run pytest tests/test_jumia_parsing.py::test_settings_have_jumia_defaults -v`
Expected: FAIL with `AttributeError` on `jumia_base_url`.

- [ ] **Step 3: Add the settings fields**

In `src/zokomart_hub/config.py`, inside the `Settings` class after the `# Supplier` block (around line 50) and before `# App`, add:

```python
    # Local price-monitoring database (PostgreSQL)
    database_url: str = ""  # e.g. postgresql+psycopg://user:pass@localhost:5432/zokomart_monitor

    # Jumia (competitor price monitoring)
    jumia_base_url: str = "https://www.jumia.com.gh"
    jumia_search_query: str = "morgan"
```

- [ ] **Step 4: Run test to verify it passes**

Run: `uv run pytest tests/test_jumia_parsing.py::test_settings_have_jumia_defaults -v`
Expected: PASS.

- [ ] **Step 5: Update example config files**

Append to `.env.example`:

```bash

# ─── Local price-monitoring DB (PostgreSQL, psycopg3) ─────────────────
# Used by the Jumia competitor price-monitoring flow.
DATABASE_URL=postgresql+psycopg://zokomart:changeme@localhost:5432/zokomart_monitor
```

In `config/settings.example.yaml`, add under `schedules:` (after the `odoo_to_woo` block):

```yaml
  jumia_to_db:
    enabled: true
    # Daily competitor price scrape. Cron in server local time.
    cron: "0 3 * * *"
```

And add a new top-level block at the end of `config/settings.example.yaml`:

```yaml
# Jumia competitor price-monitoring scraper
jumia:
  max_pages: 0               # 0 = follow all pages; N = cap at N pages
  request_delay_seconds: 1.5 # politeness delay between Jumia requests
  user_agent: "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36"
```

- [ ] **Step 6: Commit**

```bash
git add src/zokomart_hub/config.py .env.example config/settings.example.yaml tests/test_jumia_parsing.py
git commit -m "feat(config): add database_url + jumia settings"
```

---

## Task 4: SQLAlchemy ORM tables

**Files:**
- Create: `src/zokomart_hub/storage/__init__.py`
- Create: `src/zokomart_hub/storage/tables.py`
- Test: `tests/test_jumia_parsing.py`

- [ ] **Step 1: Write the failing test**

Add to `tests/test_jumia_parsing.py`:

```python
def test_orm_tables_exist():
    from zokomart_hub.storage.tables import (
        Base,
        JumiaPriceSnapshotRow,
        JumiaProductRow,
    )

    assert JumiaProductRow.__tablename__ == "jumia_products"
    assert JumiaPriceSnapshotRow.__tablename__ == "jumia_price_snapshots"
    # snapshot has the (product_id, scraped_date) uniqueness for idempotency
    cols = {c.name for c in JumiaPriceSnapshotRow.__table__.columns}
    assert {"product_id", "scraped_date", "price", "rating"} <= cols
    assert "jumia_products" in Base.metadata.tables
```

- [ ] **Step 2: Run test to verify it fails**

Run: `uv run pytest tests/test_jumia_parsing.py::test_orm_tables_exist -v`
Expected: FAIL with `ModuleNotFoundError: zokomart_hub.storage`.

- [ ] **Step 3: Create the package marker**

Create `src/zokomart_hub/storage/__init__.py`:

```python
"""Local persistence layer (PostgreSQL via SQLAlchemy) — the Hub's first datastore."""
```

- [ ] **Step 4: Create the ORM tables**

Create `src/zokomart_hub/storage/tables.py`:

```python
"""SQLAlchemy ORM tables for Jumia competitor price monitoring.

Two tables:
* ``jumia_products`` — master, one row per product (dedupe by Jumia SKU).
* ``jumia_price_snapshots`` — one row per product per day (the time series).
"""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import (
    ForeignKey,
    Numeric,
    String,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


class Base(DeclarativeBase):
    pass


class JumiaProductRow(Base):
    __tablename__ = "jumia_products"

    id: Mapped[int] = mapped_column(primary_key=True)
    sku: Mapped[str] = mapped_column(String, unique=True, index=True)
    name: Mapped[str] = mapped_column(String)
    url: Mapped[str] = mapped_column(String)
    first_seen_at: Mapped[datetime] = mapped_column(server_default=func.now())
    last_seen_at: Mapped[datetime] = mapped_column(
        server_default=func.now(), onupdate=func.now()
    )

    snapshots: Mapped[list[JumiaPriceSnapshotRow]] = relationship(
        back_populates="product"
    )


class JumiaPriceSnapshotRow(Base):
    __tablename__ = "jumia_price_snapshots"
    __table_args__ = (
        UniqueConstraint("product_id", "scraped_date", name="uq_snapshot_product_date"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    product_id: Mapped[int] = mapped_column(ForeignKey("jumia_products.id"))
    scraped_date: Mapped[date] = mapped_column(index=True)
    scraped_at: Mapped[datetime] = mapped_column()
    name: Mapped[str] = mapped_column(String)
    image_url: Mapped[str | None] = mapped_column(String, nullable=True)
    price: Mapped[Decimal] = mapped_column(Numeric(12, 2))
    old_price: Mapped[Decimal | None] = mapped_column(Numeric(12, 2), nullable=True)
    currency: Mapped[str] = mapped_column(String, default="GHS")
    stock_status: Mapped[str | None] = mapped_column(String, nullable=True)
    stock_quantity: Mapped[int | None] = mapped_column(nullable=True)
    rating: Mapped[float | None] = mapped_column(nullable=True)
    rating_count: Mapped[int | None] = mapped_column(nullable=True)

    product: Mapped[JumiaProductRow] = relationship(back_populates="snapshots")
```

- [ ] **Step 5: Run test to verify it passes**

Run: `uv run pytest tests/test_jumia_parsing.py::test_orm_tables_exist -v`
Expected: PASS.

- [ ] **Step 6: Commit**

```bash
git add src/zokomart_hub/storage/__init__.py src/zokomart_hub/storage/tables.py tests/test_jumia_parsing.py
git commit -m "feat(storage): add Jumia ORM tables"
```

---

## Task 5: Database engine + session factory

**Files:**
- Create: `src/zokomart_hub/storage/database.py`
- Test: `tests/test_jumia_parsing.py`

- [ ] **Step 1: Write the failing test**

Add to `tests/test_jumia_parsing.py`:

```python
def test_make_engine_and_session_with_sqlite(tmp_path):
    from zokomart_hub.storage.database import init_db, session_scope
    from zokomart_hub.storage.tables import JumiaProductRow

    url = f"sqlite+pysqlite:///{tmp_path / 'test.db'}"
    init_db(url)  # should create tables without error
    with session_scope(url) as s:
        s.add(JumiaProductRow(sku="X1", name="n", url="u"))
    with session_scope(url) as s:
        rows = s.query(JumiaProductRow).all()
        assert len(rows) == 1
        assert rows[0].sku == "X1"
```

- [ ] **Step 2: Run test to verify it fails**

Run: `uv run pytest tests/test_jumia_parsing.py::test_make_engine_and_session_with_sqlite -v`
Expected: FAIL with `ModuleNotFoundError` on `storage.database`.

- [ ] **Step 3: Implement the database helpers**

Create `src/zokomart_hub/storage/database.py`:

```python
"""Engine + session management for the local price-monitoring database.

The production URL is PostgreSQL (``postgresql+psycopg://...``); tests pass a
SQLite URL. Engines are cached per-URL so repeated calls are cheap.
"""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from functools import lru_cache

from sqlalchemy import Engine, create_engine
from sqlalchemy.orm import Session, sessionmaker

from zokomart_hub.storage.tables import Base


@lru_cache
def get_engine(url: str) -> Engine:
    """Return a cached SQLAlchemy engine for ``url``."""
    if not url:
        raise ValueError("database_url is empty; set DATABASE_URL in .env")
    return create_engine(url, future=True)


def init_db(url: str) -> None:
    """Create all tables if they do not exist."""
    Base.metadata.create_all(get_engine(url))


@contextmanager
def session_scope(url: str) -> Iterator[Session]:
    """Provide a transactional session scope; commit on success, rollback on error."""
    factory = sessionmaker(bind=get_engine(url), future=True)
    session = factory()
    try:
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()
```

- [ ] **Step 4: Run test to verify it passes**

Run: `uv run pytest tests/test_jumia_parsing.py::test_make_engine_and_session_with_sqlite -v`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add src/zokomart_hub/storage/database.py tests/test_jumia_parsing.py
git commit -m "feat(storage): add engine + session_scope + init_db"
```

---

## Task 6: JumiaRepository (upsert product + snapshot)

**Files:**
- Create: `src/zokomart_hub/storage/jumia_repository.py`
- Test: `tests/test_jumia_repository.py`

The repository uses PostgreSQL `ON CONFLICT` upserts, so its real integration
test runs only when `TEST_DATABASE_URL` is set. The flow test (Task 9) covers
orchestration with a fake repository, so `uv run pytest` stays green without a DB.

- [ ] **Step 1: Write the failing (DB-gated) test**

Create `tests/test_jumia_repository.py`:

```python
"""Integration test for JumiaRepository — requires a real PostgreSQL.

Set TEST_DATABASE_URL (e.g. postgresql+psycopg://user:pass@localhost/zokomart_test)
to run. Skipped otherwise so the default suite needs no database.
"""

from __future__ import annotations

import os
from datetime import date, datetime
from decimal import Decimal

import pytest

from zokomart_hub.models import JumiaProduct

TEST_DB = os.environ.get("TEST_DATABASE_URL")
pytestmark = pytest.mark.skipif(not TEST_DB, reason="TEST_DATABASE_URL not set")


def _product(sku: str, price: str) -> JumiaProduct:
    return JumiaProduct(
        sku=sku,
        name=f"Morgan {sku}",
        url=f"https://www.jumia.com.gh/{sku}.html",
        image_url="https://gh.jumia.is/x.jpg",
        price=Decimal(price),
        old_price=Decimal("600.00"),
        stock_status="in stock",
        rating=4.5,
        rating_count=10,
        scraped_at=datetime(2026, 6, 5, 3, 0, 0),
    )


@pytest.fixture
def repo_factory():
    from zokomart_hub.storage.database import get_engine, init_db
    from zokomart_hub.storage.tables import Base

    init_db(TEST_DB)
    yield
    # clean up tables after the test
    Base.metadata.drop_all(get_engine(TEST_DB))
    Base.metadata.create_all(get_engine(TEST_DB))


def test_upsert_is_idempotent_per_day(repo_factory):
    from zokomart_hub.storage.database import session_scope
    from zokomart_hub.storage.jumia_repository import JumiaRepository
    from zokomart_hub.storage.tables import (
        JumiaPriceSnapshotRow,
        JumiaProductRow,
    )

    day = date(2026, 6, 5)

    # First run
    with session_scope(TEST_DB) as s:
        JumiaRepository(s).upsert_product_and_snapshot(_product("MO1", "450.00"), day)

    # Same day, price changed → should UPDATE the snapshot, not duplicate
    with session_scope(TEST_DB) as s:
        JumiaRepository(s).upsert_product_and_snapshot(_product("MO1", "475.00"), day)

    with session_scope(TEST_DB) as s:
        assert s.query(JumiaProductRow).count() == 1
        snaps = s.query(JumiaPriceSnapshotRow).all()
        assert len(snaps) == 1
        assert snaps[0].price == Decimal("475.00")
```

- [ ] **Step 2: Run test to verify it is collected and skipped**

Run: `uv run pytest tests/test_jumia_repository.py -v`
Expected: `1 skipped` (no `TEST_DATABASE_URL`). This confirms the test imports cleanly.

- [ ] **Step 3: Implement the repository**

Create `src/zokomart_hub/storage/jumia_repository.py`:

```python
"""Persist scraped Jumia products into the master + snapshot tables.

Idempotent: products upsert by ``sku``; snapshots upsert by
``(product_id, scraped_date)`` so re-running on the same day overwrites that
day's row instead of duplicating it.
"""

from __future__ import annotations

from datetime import date, datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from zokomart_hub.models import JumiaProduct
from zokomart_hub.storage.tables import JumiaPriceSnapshotRow, JumiaProductRow


class JumiaRepository:
    """Writes :class:`JumiaProduct` rows into PostgreSQL."""

    def __init__(self, session: Session) -> None:
        self._s = session

    def upsert_product_and_snapshot(
        self, product: JumiaProduct, day: date
    ) -> None:
        """Upsert the product master row and insert/update today's snapshot."""
        row = self._s.scalar(
            select(JumiaProductRow).where(JumiaProductRow.sku == product.sku)
        )
        if row is None:
            row = JumiaProductRow(
                sku=product.sku, name=product.name, url=product.url
            )
            self._s.add(row)
            self._s.flush()  # assign row.id
        else:
            row.name = product.name
            row.url = product.url
            row.last_seen_at = datetime.now()

        snap = self._s.scalar(
            select(JumiaPriceSnapshotRow).where(
                JumiaPriceSnapshotRow.product_id == row.id,
                JumiaPriceSnapshotRow.scraped_date == day,
            )
        )
        if snap is None:
            snap = JumiaPriceSnapshotRow(product_id=row.id, scraped_date=day)
            self._s.add(snap)

        snap.scraped_at = product.scraped_at
        snap.name = product.name
        snap.image_url = product.image_url
        snap.price = product.price
        snap.old_price = product.old_price
        snap.currency = product.currency
        snap.stock_status = product.stock_status
        snap.stock_quantity = product.stock_quantity
        snap.rating = product.rating
        snap.rating_count = product.rating_count
```

> Note: this uses a select-then-write pattern (works on both SQLite and
> PostgreSQL) rather than dialect-specific `INSERT ... ON CONFLICT`. The
> `UniqueConstraint` on `(product_id, scraped_date)` is the safety net against
> concurrent duplicate inserts; runs are single-threaded so the read-modify-write
> is safe.

- [ ] **Step 4: Run the test again (still skipped without DB)**

Run: `uv run pytest tests/test_jumia_repository.py -v`
Expected: `1 skipped`. (To actually exercise it: `TEST_DATABASE_URL=postgresql+psycopg://... uv run pytest tests/test_jumia_repository.py` → PASS.)

- [ ] **Step 5: Commit**

```bash
git add src/zokomart_hub/storage/jumia_repository.py tests/test_jumia_repository.py
git commit -m "feat(storage): add idempotent JumiaRepository"
```

---

## Task 7: Connector — detail-page parsing

**Files:**
- Create: `src/zokomart_hub/connectors/jumia.py`
- Create: `tests/fixtures/jumia_detail.html`
- Test: `tests/test_jumia_parsing.py`

- [ ] **Step 1: Create the detail-page fixture**

Create `tests/fixtures/jumia_detail.html` (authored, deterministic — contains a
JSON-LD Product block plus the strikethrough-price and stock markup Jumia uses):

```html
<!doctype html>
<html>
<head>
<script type="application/ld+json">
{
  "@context": "https://schema.org",
  "@type": "Product",
  "name": "Morgan 1.5L Blender MG-BL150",
  "image": "https://gh.jumia.is/unsafe/fit-in/500x500/morgan-blender.jpg",
  "sku": "MO987",
  "offers": {
    "@type": "Offer",
    "price": "450.00",
    "priceCurrency": "GHS",
    "availability": "https://schema.org/InStock"
  },
  "aggregateRating": {
    "@type": "AggregateRating",
    "ratingValue": "4.3",
    "reviewCount": "27"
  }
}
</script>
</head>
<body>
  <div class="-pvs">
    <span class="-b -ubpt -tal -fs24 -prxs" dir="ltr">GH₵ 450</span>
    <span class="-tal -gy5 -lthr -fs16 -pvs" dir="ltr">GH₵ 600</span>
    <div class="bdg _dsct _dyn -mls">-25%</div>
  </div>
  <p class="-df -i-ctr -fs12 -pvs -hr">few units left</p>
</body>
</html>
```

- [ ] **Step 2: Write the failing detail-parse test**

Add to `tests/test_jumia_parsing.py` (add `from pathlib import Path` at the top):

```python
FIXTURES = Path(__file__).parent / "fixtures"


def test_parse_detail_extracts_all_fields():
    from zokomart_hub.connectors.jumia import parse_detail

    html = (FIXTURES / "jumia_detail.html").read_text(encoding="utf-8")
    url = "https://www.jumia.com.gh/morgan-blender-MO987.html"
    p = parse_detail(html, url)

    assert p.sku == "MO987"
    assert p.name == "Morgan 1.5L Blender MG-BL150"
    assert p.url == url
    assert p.image_url == "https://gh.jumia.is/unsafe/fit-in/500x500/morgan-blender.jpg"
    assert p.price == Decimal("450.00")
    assert p.old_price == Decimal("600.00")
    assert p.currency == "GHS"
    assert p.stock_status == "in stock"
    assert p.rating == 4.3
    assert p.rating_count == 27


def test_parse_detail_falls_back_to_url_sku_without_jsonld():
    from zokomart_hub.connectors.jumia import parse_detail

    html = '<html><body><span class="-b -fs24">GH₵ 99</span></body></html>'
    p = parse_detail(html, "https://www.jumia.com.gh/thing-MO555.html")
    assert p.sku == "MO555"
    assert p.price == Decimal("99")
    assert p.old_price is None
    assert p.rating is None
```

- [ ] **Step 3: Run test to verify it fails**

Run: `uv run pytest tests/test_jumia_parsing.py -k parse_detail -v`
Expected: FAIL with `ModuleNotFoundError` on `connectors.jumia`.

- [ ] **Step 4: Implement the parsing functions**

Create `src/zokomart_hub/connectors/jumia.py`:

```python
"""Jumia Ghana connector (competitor price monitoring, web scraping).

ALL Jumia HTML knowledge lives in this file: JSON-LD extraction, CSS-selector
fallbacks, pagination. A Jumia markup change touches only this module.

Strategy: prefer the JSON-LD Product block (name/image/price/rating/availability
are stable there); fall back to selectors for the strikethrough price and stock
text, which only exist in raw HTML. Start with httpx + BeautifulSoup; escalate to
Playwright only if a page cannot be read.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal, InvalidOperation

from bs4 import BeautifulSoup

from zokomart_hub.models import JumiaProduct

_SKU_FROM_URL = re.compile(r"-(\w+)\.html")
_PRICE_NUM = re.compile(r"[\d][\d,]*\.?\d*")
_UNITS_LEFT = re.compile(r"(\d+)\s+(?:units?|items?)\s+left", re.I)

_AVAILABILITY = {
    "instock": "in stock",
    "outofstock": "out of stock",
    "limitedavailability": "limited availability",
    "preorder": "preorder",
}


@dataclass(frozen=True)
class ListingRef:
    """A product reference enumerated from a search-results page."""

    sku: str
    url: str


def _to_decimal(text: str | None) -> Decimal | None:
    if not text:
        return None
    m = _PRICE_NUM.search(text.replace(",", ""))
    if not m:
        return None
    try:
        return Decimal(m.group(0))
    except InvalidOperation:
        return None


def _sku_from_url(url: str) -> str:
    m = _SKU_FROM_URL.search(url)
    return m.group(1) if m else url


def _extract_jsonld_product(soup: BeautifulSoup) -> dict | None:
    for tag in soup.find_all("script", attrs={"type": "application/ld+json"}):
        if not tag.string:
            continue
        try:
            data = json.loads(tag.string)
        except (ValueError, TypeError):
            continue
        candidates = data if isinstance(data, list) else [data]
        for item in candidates:
            if isinstance(item, dict) and item.get("@type") == "Product":
                return item
    return None


def parse_detail(html: str, url: str) -> JumiaProduct:
    """Parse a Jumia product detail page into a :class:`JumiaProduct`."""
    soup = BeautifulSoup(html, "lxml")
    ld = _extract_jsonld_product(soup) or {}

    name = ld.get("name")
    image_url = ld.get("image")
    if isinstance(image_url, list):
        image_url = image_url[0] if image_url else None

    sku = ld.get("sku") or _sku_from_url(url)

    offers = ld.get("offers") or {}
    if isinstance(offers, list):
        offers = offers[0] if offers else {}
    price = _to_decimal(str(offers.get("price"))) if offers.get("price") else None
    currency = offers.get("priceCurrency") or "GHS"

    availability = (offers.get("availability") or "").rsplit("/", 1)[-1].lower()
    stock_status = _AVAILABILITY.get(availability)

    rating = None
    rating_count = None
    agg = ld.get("aggregateRating") or {}
    if agg:
        try:
            rating = float(agg.get("ratingValue"))
        except (TypeError, ValueError):
            rating = None
        try:
            rating_count = int(agg.get("reviewCount"))
        except (TypeError, ValueError):
            rating_count = None

    # Fallbacks from raw HTML for fields not in JSON-LD.
    if price is None:
        price_el = soup.select_one('span.-b[dir="ltr"], span.-b.-fs24, span.-fs24')
        price = _to_decimal(price_el.get_text() if price_el else None)

    if name is None:
        h1 = soup.find("h1")
        name = h1.get_text(strip=True) if h1 else sku

    # Strikethrough / was-price: a line-through element (Jumia class contains -lthr).
    old_price = None
    old_el = soup.select_one('[class*="-lthr"]')
    if old_el is not None:
        old_price = _to_decimal(old_el.get_text())

    # Stock quantity from "X units/items left" text anywhere in the page.
    stock_quantity = None
    m = _UNITS_LEFT.search(soup.get_text(" ", strip=True))
    if m:
        stock_quantity = int(m.group(1))
        if stock_status is None:
            stock_status = "few units left"

    if price is None:
        raise ValueError(f"could not parse price for {url}")

    return JumiaProduct(
        sku=sku,
        name=name,
        url=url,
        image_url=image_url,
        price=price,
        old_price=old_price,
        currency=currency,
        stock_status=stock_status,
        stock_quantity=stock_quantity,
        rating=rating,
        rating_count=rating_count,
        scraped_at=datetime.now(),
    )
```

- [ ] **Step 5: Run tests to verify they pass**

Run: `uv run pytest tests/test_jumia_parsing.py -k parse_detail -v`
Expected: both `parse_detail` tests PASS.

- [ ] **Step 6: Commit**

```bash
git add src/zokomart_hub/connectors/jumia.py tests/fixtures/jumia_detail.html tests/test_jumia_parsing.py
git commit -m "feat(connector): parse Jumia detail pages (JSON-LD + fallbacks)"
```

---

## Task 8: Connector — listing parsing + pagination

**Files:**
- Modify: `src/zokomart_hub/connectors/jumia.py`
- Create: `tests/fixtures/jumia_listing.html`
- Test: `tests/test_jumia_parsing.py`

- [ ] **Step 1: Create the listing fixture**

Create `tests/fixtures/jumia_listing.html` (two product cards + a "next page" link):

```html
<!doctype html>
<html>
<body>
<section class="card -fh">
  <div class="-paxs row _no-g _4cl-shs">
    <article class="prd _fb col c-prd">
      <a class="core" href="/morgan-blender-MO987.html" data-id="MO987"></a>
    </article>
    <article class="prd _fb col c-prd">
      <a class="core" href="/morgan-kettle-MO654.html?spm=x" data-id="MO654"></a>
    </article>
  </div>
</section>
<div class="pg-w -ptm -pbxl">
  <a aria-label="Next Page" class="pg" href="/catalog/?q=morgan&page=2"></a>
</div>
</body>
</html>
```

- [ ] **Step 2: Write the failing listing tests**

Add to `tests/test_jumia_parsing.py`:

```python
def test_parse_listing_extracts_refs_and_next_page():
    from zokomart_hub.connectors.jumia import parse_listing

    html = (FIXTURES / "jumia_listing.html").read_text(encoding="utf-8")
    refs, has_next = parse_listing(html, base_url="https://www.jumia.com.gh")

    assert has_next is True
    assert [r.sku for r in refs] == ["MO987", "MO654"]
    assert refs[0].url == "https://www.jumia.com.gh/morgan-blender-MO987.html"
    # query string stripped from the URL
    assert refs[1].url == "https://www.jumia.com.gh/morgan-kettle-MO654.html"


def test_parse_listing_no_next_page():
    from zokomart_hub.connectors.jumia import parse_listing

    html = '<html><body><article class="prd"><a class="core" href="/x-MO1.html"></a></article></body></html>'
    refs, has_next = parse_listing(html, base_url="https://www.jumia.com.gh")
    assert has_next is False
    assert refs[0].sku == "MO1"
```

- [ ] **Step 3: Run test to verify it fails**

Run: `uv run pytest tests/test_jumia_parsing.py -k parse_listing -v`
Expected: FAIL with `ImportError: cannot import name 'parse_listing'`.

- [ ] **Step 4: Implement `parse_listing`**

Add to `src/zokomart_hub/connectors/jumia.py` (after `parse_detail`; add `urljoin`, `urlsplit`, `urlunsplit` to imports):

At the top, add:

```python
from urllib.parse import urljoin, urlsplit, urlunsplit
```

At the end of the file, add:

```python
def _strip_query(url: str) -> str:
    parts = urlsplit(url)
    return urlunsplit((parts.scheme, parts.netloc, parts.path, "", ""))


def parse_listing(html: str, base_url: str) -> tuple[list[ListingRef], bool]:
    """Parse a search-results page into product refs and a has-next-page flag."""
    soup = BeautifulSoup(html, "lxml")
    refs: list[ListingRef] = []
    seen: set[str] = set()
    for a in soup.select("article.prd a.core[href]"):
        href = a.get("href")
        if not href:
            continue
        url = _strip_query(urljoin(base_url, href))
        sku = a.get("data-id") or _sku_from_url(url)
        if sku in seen:
            continue
        seen.add(sku)
        refs.append(ListingRef(sku=sku, url=url))

    has_next = soup.select_one('a[aria-label="Next Page"][href]') is not None
    return refs, has_next
```

- [ ] **Step 5: Run tests to verify they pass**

Run: `uv run pytest tests/test_jumia_parsing.py -k parse_listing -v`
Expected: both PASS.

- [ ] **Step 6: Commit**

```bash
git add src/zokomart_hub/connectors/jumia.py tests/fixtures/jumia_listing.html tests/test_jumia_parsing.py
git commit -m "feat(connector): parse Jumia listing pages + pagination"
```

---

## Task 9: Connector — `JumiaConnector` (HTTP + crawl orchestration)

**Files:**
- Modify: `src/zokomart_hub/connectors/jumia.py`
- Test: `tests/test_jumia_parsing.py`

- [ ] **Step 1: Write the failing test (HTTP mocked via a fake fetcher)**

Add to `tests/test_jumia_parsing.py`:

```python
def test_connector_fetch_all_crawls_pages_and_details():
    from zokomart_hub.connectors.jumia import JumiaConnector

    listing = (FIXTURES / "jumia_listing.html").read_text(encoding="utf-8")
    listing_p2 = (
        '<html><body><article class="prd"><a class="core" href="/x-MO111.html">'
        "</a></article></body></html>"
    )
    detail = (FIXTURES / "jumia_detail.html").read_text(encoding="utf-8")

    pages = {
        "https://www.jumia.com.gh/catalog/?q=morgan&page=1": listing,
        "https://www.jumia.com.gh/catalog/?q=morgan&page=2": listing_p2,
    }

    def fake_fetch(url: str) -> str:
        if "catalog" in url:
            return pages[url]
        return detail  # every product detail returns the same fixture

    c = JumiaConnector(
        base_url="https://www.jumia.com.gh",
        search_query="morgan",
        request_delay=0,
        fetcher=fake_fetch,
    )
    products = list(c.fetch_all())
    # page 1 has 2 cards, page 2 has 1 card → 3 products
    assert len(products) == 3
    assert all(p.sku == "MO987" for p in products)  # detail JSON-LD sku wins
```

- [ ] **Step 2: Run test to verify it fails**

Run: `uv run pytest tests/test_jumia_parsing.py -k connector_fetch_all -v`
Expected: FAIL with `ImportError: cannot import name 'JumiaConnector'`.

- [ ] **Step 3: Implement `JumiaConnector`**

Add to `src/zokomart_hub/connectors/jumia.py` (add `from collections.abc import Callable, Iterator`, `import time`, `import httpx` at the top):

```python
import time
from collections.abc import Callable, Iterator

import httpx
```

At the end of the file, add:

```python
_DEFAULT_UA = (
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/124.0 Safari/537.36"
)


class JumiaConnector:
    """Crawls the Jumia search results and product detail pages."""

    def __init__(
        self,
        base_url: str,
        search_query: str,
        *,
        max_pages: int = 0,
        request_delay: float = 1.5,
        user_agent: str = _DEFAULT_UA,
        fetcher: Callable[[str], str] | None = None,
    ) -> None:
        self._base_url = base_url.rstrip("/")
        self._query = search_query
        self._max_pages = max_pages
        self._delay = request_delay
        self._client = httpx.Client(
            headers={"User-Agent": user_agent},
            timeout=30.0,
            follow_redirects=True,
        )
        self._fetch = fetcher or self._http_get

    def _http_get(self, url: str) -> str:
        resp = self._client.get(url)
        resp.raise_for_status()
        return resp.text

    def iter_listing_refs(self) -> Iterator[ListingRef]:
        """Yield product refs across all (or up to ``max_pages``) search pages."""
        page = 1
        while True:
            url = f"{self._base_url}/catalog/?q={self._query}&page={page}"
            html = self._fetch(url)
            refs, has_next = parse_listing(html, self._base_url)
            yield from refs
            page += 1
            if not has_next or (self._max_pages and page > self._max_pages):
                break
            if self._delay:
                time.sleep(self._delay)

    def fetch_all(self) -> Iterator[JumiaProduct]:
        """Yield a fully-parsed product for every ref found in the listings.

        Per-product fetch/parse errors propagate to the caller (the flow), which
        logs and skips them — one bad product never aborts the crawl.
        """
        for ref in self.iter_listing_refs():
            if self._delay:
                time.sleep(self._delay)
            html = self._fetch(ref.url)
            yield parse_detail(html, ref.url)

    def close(self) -> None:
        self._client.close()
```

- [ ] **Step 4: Run test to verify it passes**

Run: `uv run pytest tests/test_jumia_parsing.py -k connector_fetch_all -v`
Expected: PASS.

- [ ] **Step 5: Run the whole parsing suite + lint**

Run: `uv run pytest tests/test_jumia_parsing.py -v && uv run ruff check src/zokomart_hub/connectors/jumia.py`
Expected: all PASS, ruff clean.

- [ ] **Step 6: Commit**

```bash
git add src/zokomart_hub/connectors/jumia.py tests/test_jumia_parsing.py
git commit -m "feat(connector): add JumiaConnector crawl orchestration"
```

---

## Task 10: Flow — `sync/jumia_to_db.py`

**Files:**
- Create: `src/zokomart_hub/sync/jumia_to_db.py`
- Test: `tests/test_jumia_flow.py`

- [ ] **Step 1: Write the failing test (fake connector + fake repo)**

Create `tests/test_jumia_flow.py`:

```python
"""Flow orchestration tests — no network, no database (fakes for both)."""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal

from zokomart_hub.models import JumiaProduct
from zokomart_hub.sync.jumia_to_db import run_jumia_to_db


def _p(sku: str) -> JumiaProduct:
    return JumiaProduct(
        sku=sku,
        name=f"Morgan {sku}",
        url=f"https://www.jumia.com.gh/{sku}.html",
        price=Decimal("100.00"),
        scraped_at=datetime(2026, 6, 5, 3, 0, 0),
    )


class FakeConnector:
    def __init__(self, products):
        self._products = products

    def fetch_all(self):
        yield from self._products

    def close(self):
        pass


class FakeRepo:
    def __init__(self):
        self.saved = []

    def upsert_product_and_snapshot(self, product, day):
        if product.sku == "BAD":
            raise ValueError("boom")
        self.saved.append((product.sku, day))


def test_flow_stores_every_product():
    repo = FakeRepo()
    conn = FakeConnector([_p("MO1"), _p("MO2")])
    result = run_jumia_to_db(connector=conn, repo=repo)
    assert result == {"ok": 2, "failed": 0}
    assert {s for s, _ in repo.saved} == {"MO1", "MO2"}


def test_flow_isolates_a_failing_product():
    repo = FakeRepo()
    conn = FakeConnector([_p("MO1"), _p("BAD"), _p("MO2")])
    result = run_jumia_to_db(connector=conn, repo=repo)
    assert result == {"ok": 2, "failed": 1}
    assert {s for s, _ in repo.saved} == {"MO1", "MO2"}


def test_flow_dry_run_writes_nothing():
    repo = FakeRepo()
    conn = FakeConnector([_p("MO1"), _p("MO2")])
    result = run_jumia_to_db(connector=conn, repo=repo, dry_run=True)
    assert result == {"ok": 2, "failed": 0}
    assert repo.saved == []
```

- [ ] **Step 2: Run test to verify it fails**

Run: `uv run pytest tests/test_jumia_flow.py -v`
Expected: FAIL with `ModuleNotFoundError` on `sync.jumia_to_db`.

- [ ] **Step 3: Implement the flow**

Create `src/zokomart_hub/sync/jumia_to_db.py`:

```python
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
        user_agent=knobs.get("user_agent")
        or "Mozilla/5.0 (compatible; ZokoMartHub/1.0)",
    )
    try:
        if dry_run:
            class _NullRepo:
                def upsert_product_and_snapshot(self, product, day):  # noqa: D401
                    pass

            return run_jumia_to_db(connector, _NullRepo(), dry_run=True)
        with session_scope(settings.database_url) as session:
            repo = JumiaRepository(session)
            return run_jumia_to_db(connector, repo, dry_run=False)
    finally:
        connector.close()
```

- [ ] **Step 4: Run test to verify it passes**

Run: `uv run pytest tests/test_jumia_flow.py -v`
Expected: all 3 PASS.

- [ ] **Step 5: Commit**

```bash
git add src/zokomart_hub/sync/jumia_to_db.py tests/test_jumia_flow.py
git commit -m "feat(flow): add jumia_to_db scrape→store flow"
```

---

## Task 11: CLI commands `init-db` and `sync-jumia`

**Files:**
- Modify: `src/zokomart_hub/cli.py`
- Test: `tests/test_jumia_flow.py`

- [ ] **Step 1: Write the failing test (CLI via typer's CliRunner)**

Add to `tests/test_jumia_flow.py`:

```python
def test_cli_sync_jumia_dry_run(monkeypatch):
    from typer.testing import CliRunner

    from zokomart_hub import cli

    called = {}

    def fake_run_from_config(settings, *, dry_run):
        called["dry_run"] = dry_run
        return {"ok": 5, "failed": 0}

    monkeypatch.setattr(
        "zokomart_hub.sync.jumia_to_db.run_from_config", fake_run_from_config
    )

    result = CliRunner().invoke(cli.app, ["sync-jumia", "--dry-run"])
    assert result.exit_code == 0
    assert called["dry_run"] is True
    assert "5 ok" in result.stdout
```

- [ ] **Step 2: Run test to verify it fails**

Run: `uv run pytest tests/test_jumia_flow.py::test_cli_sync_jumia_dry_run -v`
Expected: FAIL — `sync-jumia` command does not exist (non-zero exit).

- [ ] **Step 3: Add the CLI commands**

In `src/zokomart_hub/cli.py`, add after the existing `sync_woo` command (before `if __name__`):

```python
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
```

> Typer maps the function name `sync_jumia` to the CLI command `sync-jumia`
> (and `init_db` → `init-db`).

- [ ] **Step 4: Run test to verify it passes**

Run: `uv run pytest tests/test_jumia_flow.py::test_cli_sync_jumia_dry_run -v`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add src/zokomart_hub/cli.py tests/test_jumia_flow.py
git commit -m "feat(cli): add init-db and sync-jumia commands"
```

---

## Task 12: Scheduler — register the daily job

**Files:**
- Modify: `src/zokomart_hub/scheduler.py`
- Test: `tests/test_jumia_flow.py`

- [ ] **Step 1: Write the failing test**

Add to `tests/test_jumia_flow.py`:

```python
def test_build_scheduler_registers_enabled_jumia_job():
    from zokomart_hub.scheduler import build_scheduler

    file_config = {
        "schedules": {"jumia_to_db": {"enabled": True, "cron": "0 3 * * *"}}
    }
    sched = build_scheduler(file_config)
    job_ids = {j.id for j in sched.get_jobs()}
    assert "jumia_to_db" in job_ids


def test_build_scheduler_skips_disabled_job():
    from zokomart_hub.scheduler import build_scheduler

    file_config = {"schedules": {"jumia_to_db": {"enabled": False, "cron": "0 3 * * *"}}}
    sched = build_scheduler(file_config)
    assert {j.id for j in sched.get_jobs()} == set()
```

- [ ] **Step 2: Run test to verify it fails**

Run: `uv run pytest tests/test_jumia_flow.py -k build_scheduler -v`
Expected: FAIL with `ImportError: cannot import name 'build_scheduler'`.

- [ ] **Step 3: Implement `build_scheduler` and wire `main`**

Replace the body of `src/zokomart_hub/scheduler.py` with:

```python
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
```

- [ ] **Step 4: Run test to verify it passes**

Run: `uv run pytest tests/test_jumia_flow.py -k build_scheduler -v`
Expected: both PASS.

- [ ] **Step 5: Commit**

```bash
git add src/zokomart_hub/scheduler.py tests/test_jumia_flow.py
git commit -m "feat(scheduler): register daily jumia_to_db job"
```

---

## Task 13: Full suite + lint + format

**Files:** none (verification)

- [ ] **Step 1: Run the full test suite**

Run: `uv run pytest`
Expected: all pass; `tests/test_jumia_repository.py` shows `1 skipped` (no DB).

- [ ] **Step 2: Lint**

Run: `uv run ruff check .`
Expected: no errors. Fix any reported issues, re-run.

- [ ] **Step 3: Format**

Run: `uv run ruff format .`
Expected: files formatted (or already formatted).

- [ ] **Step 4: Commit any lint/format changes**

```bash
git add -A
git commit -m "chore: lint + format Jumia monitoring code" || echo "nothing to commit"
```

---

## Task 14: Manual smoke test against live Jumia (optional, human-run)

**Files:** none. This validates the authored fixtures match reality.

- [ ] **Step 1: Configure a local PostgreSQL**

Create a database and set `DATABASE_URL` in `.env`:
```
postgresql+psycopg://zokomart:<pw>@localhost:5432/zokomart_monitor
```
Copy `config/settings.example.yaml` → `config/settings.yaml`.

- [ ] **Step 2: Create tables**

Run: `uv run zokomart init-db`
Expected: "Database tables created."

- [ ] **Step 3: Dry run (no DB writes, exercises live scraping)**

Run: `uv run zokomart sync-jumia --dry-run`
Expected: a non-zero "N ok" count. If `0 ok` or parse errors appear, the live
Jumia HTML differs from the fixtures — capture a real page into
`tests/fixtures/`, update the selectors in `connectors/jumia.py`, and re-run the
parsing tests. (This is the empirical-validation step from `CLAUDE.md`.)

- [ ] **Step 4: Real run**

Run: `uv run zokomart sync-jumia`
Then verify rows exist:
```sql
SELECT COUNT(*) FROM jumia_products;
SELECT sku, price, old_price, rating FROM jumia_price_snapshots ORDER BY scraped_at DESC LIMIT 10;
```

---

## Self-Review Notes

- **Spec coverage:** image URL (Task 7), name/price/old_price (Task 7), stock status+quantity (Task 7), ratings (Task 7), all-pages pagination (Tasks 8–9), detail-page visits (Task 9), PostgreSQL two-table time series (Tasks 4–6), idempotency by sku + (product_id, scraped_date) (Task 6), daily schedule (Task 12), CLI (Task 11), config (Task 3), deps (Task 1), tests/fixtures (Tasks 7–12). All covered.
- **Type consistency:** `JumiaConnector.fetch_all()` / `iter_listing_refs()`, `JumiaRepository.upsert_product_and_snapshot(product, day)`, `run_jumia_to_db(connector, repo, *, dry_run)`, `parse_detail(html, url)`, `parse_listing(html, base_url) -> (refs, has_next)`, `ListingRef(sku, url)` — names are consistent across tasks.
- **Idempotency note:** repository uses read-modify-write (portable across SQLite tests and PostgreSQL prod) with a `UniqueConstraint` safety net; runs are single-threaded.
- **DB-free CI:** flow/CLI/scheduler tests use fakes or SQLite; only `test_jumia_repository.py` needs PostgreSQL and is skipped without `TEST_DATABASE_URL`.
