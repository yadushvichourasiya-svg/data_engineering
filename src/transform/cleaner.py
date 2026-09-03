"""Product data cleaning functions."""

from decimal import Decimal, InvalidOperation
from typing import Any


def _text(value: Any, max_length: int | None = None) -> str | None:
    if value is None:
        return None
    cleaned = " ".join(str(value).strip().split())
    if not cleaned:
        return None
    return cleaned[:max_length] if max_length else cleaned


def _number(value: Any, default: Decimal = Decimal("0")) -> Decimal:
    try:
        number = Decimal(str(value))
        return number if number >= 0 else default
    except (InvalidOperation, TypeError, ValueError):
        return default


def clean_products(products: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Remove invalid/duplicate records and normalize all database fields."""
    cleaned_products: list[dict[str, Any]] = []
    seen_ids: set[int] = set()
    for product in products:
        try:
            product_id = int(product.get("id"))
        except (TypeError, ValueError):
            continue
        title = _text(product.get("title"), 255)
        if product_id <= 0 or product_id in seen_ids or not title:
            continue
        seen_ids.add(product_id)
        cleaned_products.append({
            "id": product_id,
            "title": title,
            "description": _text(product.get("description")),
            "category": _text(product.get("category"), 100),
            "price": _number(product.get("price")),
            "discount_percentage": _number(product.get("discountPercentage")),
            "rating": min(_number(product.get("rating")), Decimal("5")),
            "stock": int(_number(product.get("stock"))),
            "brand": _text(product.get("brand"), 100),
            "thumbnail": _text(product.get("thumbnail"), 500),
        })
    return cleaned_products
