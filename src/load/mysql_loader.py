"""MySQL loading functions."""

import json
from typing import Any

from utils.database import connect_to_mysql


def ensure_audit_tables() -> None:
    """Create operational audit tables used by each ETL execution."""
    connection = connect_to_mysql()
    try:
        cursor = connection.cursor()
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS etl_runs (
                id BIGINT AUTO_INCREMENT PRIMARY KEY,
                pipeline_name VARCHAR(100) NOT NULL,
                status VARCHAR(20) NOT NULL,
                started_at DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
                finished_at DATETIME(6) NULL,
                raw_records INT NOT NULL DEFAULT 0,
                processed_records INT NOT NULL DEFAULT 0,
                loaded_records INT NOT NULL DEFAULT 0,
                error_message TEXT NULL
            )
        """)
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS api_responses (
                id BIGINT AUTO_INCREMENT PRIMARY KEY,
                etl_run_id BIGINT NOT NULL,
                api_url VARCHAR(1000) NOT NULL,
                http_status INT NOT NULL,
                record_count INT NOT NULL,
                raw_file_path VARCHAR(1024) NULL,
                received_at DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
                CONSTRAINT fk_api_response_run FOREIGN KEY (etl_run_id) REFERENCES etl_runs(id)
            )
        """)
        connection.commit()
    finally:
        connection.close()


def start_etl_run() -> int:
    ensure_audit_tables()
    connection = connect_to_mysql()
    try:
        cursor = connection.cursor()
        cursor.execute("INSERT INTO etl_runs (pipeline_name, status) VALUES ('user_analytics', 'RUNNING')")
        connection.commit()
        return cursor.lastrowid
    finally:
        connection.close()


def record_api_response(run_id: int, api_url: str, record_count: int, raw_file_path: str) -> None:
    connection = connect_to_mysql()
    try:
        cursor = connection.cursor()
        cursor.execute("""
            INSERT INTO api_responses (etl_run_id, api_url, http_status, record_count, raw_file_path)
            VALUES (%s, %s, %s, %s, %s)
        """, (run_id, api_url, 200, record_count, raw_file_path))
        connection.commit()
    finally:
        connection.close()


def finish_etl_run(run_id: int, status: str, raw: int, processed: int, loaded: int, error: str | None = None) -> None:
    connection = connect_to_mysql()
    try:
        cursor = connection.cursor()
        cursor.execute("""
            UPDATE etl_runs SET status=%s, finished_at=CURRENT_TIMESTAMP(6), raw_records=%s,
                processed_records=%s, loaded_records=%s, error_message=%s WHERE id=%s
        """, (status, raw, processed, loaded, error, run_id))
        connection.commit()
    finally:
        connection.close()


def load_products(products: list[dict[str, Any]]) -> int:
    """Create the target table if required and idempotently upsert products."""
    if not products:
        return 0
    connection = connect_to_mysql()
    try:
        cursor = connection.cursor()
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS products (
                id INT PRIMARY KEY, title VARCHAR(255) NOT NULL, description TEXT,
                category VARCHAR(100), price DECIMAL(10,2), discount_percentage DECIMAL(10,2),
                rating DECIMAL(4,2), stock INT, brand VARCHAR(100), thumbnail VARCHAR(500),
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP
            )
        """)
        cursor.executemany("""
            INSERT INTO products (id, title, description, category, price, discount_percentage,
                rating, stock, brand, thumbnail)
            VALUES (%(id)s, %(title)s, %(description)s, %(category)s, %(price)s,
                %(discount_percentage)s, %(rating)s, %(stock)s, %(brand)s, %(thumbnail)s)
            ON DUPLICATE KEY UPDATE title=VALUES(title), description=VALUES(description),
                category=VALUES(category), price=VALUES(price),
                discount_percentage=VALUES(discount_percentage), rating=VALUES(rating),
                stock=VALUES(stock), brand=VALUES(brand), thumbnail=VALUES(thumbnail)
        """, products)
        connection.commit()
        return len(products)
    finally:
        connection.close()


def load_resource_records(resource: str, records: list[dict[str, Any]]) -> int:
    """Upsert a complete DummyJSON resource into its dedicated JSON table."""
    table_name = f"dummyjson_{resource}"
    if not resource.replace("_", "").isalnum() or not records:
        return 0

    rows: list[tuple[int, str]] = []
    for record in records:
        try:
            record_id = int(record["id"])
        except (KeyError, TypeError, ValueError):
            continue
        rows.append((record_id, json.dumps(record, ensure_ascii=False, default=str)))
    if not rows:
        return 0

    connection = connect_to_mysql()
    try:
        cursor = connection.cursor()
        cursor.execute(f"""
            CREATE TABLE IF NOT EXISTS `{table_name}` (
                id INT PRIMARY KEY,
                payload JSON NOT NULL,
                synced_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
                    ON UPDATE CURRENT_TIMESTAMP
            )
        """)
        cursor.executemany(f"""
            INSERT INTO `{table_name}` (id, payload) VALUES (%s, CAST(%s AS JSON))
            ON DUPLICATE KEY UPDATE payload=VALUES(payload), synced_at=CURRENT_TIMESTAMP
        """, rows)
        connection.commit()
        return len(rows)
    finally:
        connection.close()
