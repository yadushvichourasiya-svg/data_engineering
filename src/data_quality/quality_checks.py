"""Data quality checks for source payloads and loaded MySQL tables."""

from decimal import Decimal
from typing import Any

from extract.api_client import RESOURCE_NAMES
from utils.database import connect_to_mysql
from utils.logger import get_logger


logger = get_logger("data_quality", "data_quality.log")


def run_pre_load_data_quality_checks(
    resource_data: dict[str, list[dict[str, Any]]], products: list[dict[str, Any]],
) -> dict[str, bool]:
    """Validate extracted and transformed data before any target-table write."""
    resource_counts = {resource: len(resource_data.get(resource, [])) for resource in RESOURCE_NAMES}
    checks = {
        "all DummyJSON resources have rows": all(resource_counts.values()),
        "typed products has rows": bool(products),
        "product IDs are unique": len({product["id"] for product in products}) == len(products),
        "titles are never null or blank": all(bool(product["title"].strip()) for product in products),
        "price and stock are non-negative": all(
            product["price"] >= Decimal("0") and product["stock"] >= 0 for product in products
        ),
        "ratings are between 0 and 5": all(Decimal("0") <= product["rating"] <= Decimal("5") for product in products),
    }
    failed_checks = [name for name, passed in checks.items() if not passed]
    status = "PASSED" if not failed_checks else "FAILED"
    logger.info(
        "PRE-LOAD DATA QUALITY | records=%d | status=%s | checks=%d/%d%s",
        sum(resource_counts.values()),
        status,
        len(checks) - len(failed_checks),
        len(checks),
        f" | failed={', '.join(failed_checks)}" if failed_checks else "",
    )
    if failed_checks:
        raise AssertionError(f"Pre-load data quality checks failed: {', '.join(failed_checks)}")
    return checks


def _scalar(cursor, query: str) -> int:
    cursor.execute(query)
    return int(cursor.fetchone()[0])


def run_data_quality_checks() -> dict[str, bool]:
    """Log one concise quality summary and fail the task when a check fails."""
    connection = connect_to_mysql()
    try:
        cursor = connection.cursor()
        resource_counts = {
            resource: _scalar(cursor, f"SELECT COUNT(*) FROM `dummyjson_{resource}`")
            for resource in RESOURCE_NAMES
        }
        total_records = sum(resource_counts.values())
        checks = {
            "all DummyJSON resource tables have rows": all(resource_counts.values()),
            "typed products table has rows": _scalar(cursor, "SELECT COUNT(*) FROM products") > 0,
            "product IDs are unique": _scalar(cursor, "SELECT COUNT(*) - COUNT(DISTINCT id) FROM products") == 0,
            "titles are never null or blank": _scalar(cursor, "SELECT COUNT(*) FROM products WHERE title IS NULL OR TRIM(title) = ''") == 0,
            "price and stock are non-negative": _scalar(cursor, "SELECT COUNT(*) FROM products WHERE price < 0 OR stock < 0") == 0,
            "ratings are between 0 and 5": _scalar(cursor, "SELECT COUNT(*) FROM products WHERE rating < 0 OR rating > 5") == 0,
        }
    finally:
        connection.close()

    failed_checks = [name for name, passed in checks.items() if not passed]
    passed_checks = len(checks) - len(failed_checks)
    status = "PASSED" if not failed_checks else "FAILED"
    logger.info(
        "DATA QUALITY | records=%d | status=%s | checks=%d/%d%s",
        total_records,
        status,
        passed_checks,
        len(checks),
        f" | failed={', '.join(failed_checks)}" if failed_checks else "",
    )
    if failed_checks:
        raise AssertionError(f"Data quality checks failed: {', '.join(failed_checks)}")
    return checks
