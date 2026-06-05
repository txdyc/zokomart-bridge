"""Tests for the Jumia connector's pure parsing functions and model."""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from pathlib import Path

from zokomart_hub.models import JumiaProduct

FIXTURES = Path(__file__).parent / "fixtures"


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


def test_settings_have_jumia_defaults():
    from zokomart_hub.config import Settings

    s = Settings(_env_file=None)
    assert s.jumia_base_url == "https://www.jumia.com.gh"
    assert s.jumia_search_query == "morgan"
    assert s.database_url == ""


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

    html = (
        '<html><body><article class="prd">'
        '<a class="core" href="/x-MO1.html"></a></article></body></html>'
    )
    refs, has_next = parse_listing(html, base_url="https://www.jumia.com.gh")
    assert has_next is False
    assert refs[0].sku == "MO1"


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


def test_parse_detail_handles_graph_and_list_type():
    from zokomart_hub.connectors.jumia import parse_detail

    html = """<html><head>
    <script type="application/ld+json">
    {"@context":"https://schema.org","@graph":[
      {"@type":"BreadcrumbList"},
      {"@type":["Product"],"name":"Morgan Fan","sku":"MO321",
       "image":"https://gh.jumia.is/fan.jpg",
       "offers":{"@type":"Offer","price":"120.00","priceCurrency":"GHS",
        "availability":"https://schema.org/InStock"},
       "aggregateRating":{"@type":"AggregateRating","ratingValue":"4.0","reviewCount":"3"}}
    ]}
    </script></head><body></body></html>"""
    p = parse_detail(html, "https://www.jumia.com.gh/morgan-fan-MO321.html")
    assert p.sku == "MO321"
    assert p.name == "Morgan Fan"
    assert p.price == Decimal("120.00")
    assert p.stock_status == "in stock"
    assert p.rating == 4.0
    assert p.rating_count == 3
