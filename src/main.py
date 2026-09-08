"""Orchestrate API extraction, cleaning, local audit files, and MySQL loading."""

import json
import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from extract.api_client import RESOURCE_NAMES, fetch_all_resources
from data_quality.quality_checks import run_pre_load_data_quality_checks
from load.mysql_loader import build_data_warehouse, finish_etl_run, load_products, load_resource_records, record_api_response, start_etl_run
from transform.cleaner import clean_products
from utils.logger import PROJECT_ROOT, get_logger


logger = get_logger("pipeline", "app.log")
DUMMYJSON_BASE_URL = os.getenv("DUMMYJSON_BASE_URL", "https://dummyjson.com")
SNAPSHOT_RETENTION = int(os.getenv("SNAPSHOT_RETENTION", "10"))


def _write_snapshot(folder: str, resource: str, records: list[dict[str, Any]]) -> Path:
    """Save each pipeline stage as a timestamped JSON audit file."""
    target_dir = PROJECT_ROOT / "data" / folder
    target_dir.mkdir(parents=True, exist_ok=True)
    timestamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    path = target_dir / f"{resource}_{timestamp}.json"
    with path.open("w", encoding="utf-8") as output_file:
        json.dump(records, output_file, ensure_ascii=False, indent=2, default=str)
    _remove_old_snapshots(target_dir)
    logger.info("Saved %d %s records to %s", len(records), resource, path)
    return path


def _remove_old_snapshots(folder: Path) -> None:
    """Keep only the newest audit snapshots so repeated DAG runs do not fill disk."""
    snapshots = sorted(folder.glob("*_*.json"), key=lambda item: item.stat().st_mtime, reverse=True)
    for snapshot in snapshots[max(SNAPSHOT_RETENTION, 0) :]:
        snapshot.unlink()
        logger.info("Removed old snapshot %s", snapshot)


def run_pipeline() -> int:
    """Run extract, transform, persist audit snapshots, and load steps."""
    resource_data: dict[str, list[dict[str, Any]]] = {}
    cleaned_products: list[dict[str, Any]] = []
    run_id: int | None = None
    try:
        resource_data = fetch_all_resources(DUMMYJSON_BASE_URL)
        raw_count = sum(len(records) for records in resource_data.values())
        cleaned_products = clean_products(resource_data["products"])
        run_pre_load_data_quality_checks(resource_data, cleaned_products)

        run_id = start_etl_run()
        logger.info("ETL run %d started. Source API: %s", run_id, DUMMYJSON_BASE_URL)
        loaded = 0
        for resource in RESOURCE_NAMES:
            records = resource_data[resource]
            raw_path = _write_snapshot("raw_data", resource, records)
            record_api_response(run_id, f"{DUMMYJSON_BASE_URL}/{resource}?limit=0", len(records), str(raw_path))
            resource_loaded = load_resource_records(resource, records)
            loaded += resource_loaded
            logger.info("ETL run %d | %s: fetched=%d, loaded=%d", run_id, resource, len(records), resource_loaded)

        _write_snapshot("processed_data", "products", cleaned_products)
        typed_products_loaded = load_products(cleaned_products)
        build_data_warehouse()
        finish_etl_run(run_id, "SUCCESS", raw_count, raw_count, loaded)
        logger.info(
            "ETL run %d completed: resources=%d, fetched=%d, loaded=%d, typed_products=%d",
            run_id, len(RESOURCE_NAMES), raw_count, loaded, typed_products_loaded,
        )
        return loaded
    except Exception as error:
        raw_count = sum(len(records) for records in resource_data.values())
        if run_id is not None:
            finish_etl_run(run_id, "FAILED", raw_count, len(cleaned_products), 0, str(error)[:65535])
            logger.exception("ETL run %d failed", run_id)
        else:
            logger.exception("Pre-load validation failed before the ETL run started")
        raise


if __name__ == "__main__":
    run_pipeline()
