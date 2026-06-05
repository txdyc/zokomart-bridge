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
from urllib.parse import urljoin, urlsplit, urlunsplit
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
