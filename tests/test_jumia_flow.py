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
