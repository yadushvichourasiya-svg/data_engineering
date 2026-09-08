"""MySQL loading functions."""

import re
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


def build_data_warehouse() -> None:
    """Refresh the dashboard star schema from the relational DummyJSON tables."""
    connection = connect_to_mysql()
    try:
        cursor = connection.cursor()
        cursor.execute("CREATE SCHEMA IF NOT EXISTS data_warehouse")
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS data_warehouse.dim_users (
                user_key BIGINT AUTO_INCREMENT PRIMARY KEY,
                source_user_id BIGINT NOT NULL UNIQUE,
                full_name VARCHAR(255), email VARCHAR(255), gender VARCHAR(50),
                age INT, city VARCHAR(100), state VARCHAR(100), country VARCHAR(100)
            )
        """)
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS data_warehouse.dim_categories (
                category_key INT AUTO_INCREMENT PRIMARY KEY,
                category_name VARCHAR(100) NOT NULL UNIQUE
            )
        """)
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS data_warehouse.dim_products (
                product_key BIGINT AUTO_INCREMENT PRIMARY KEY,
                source_product_id BIGINT NOT NULL UNIQUE,
                category_key INT NULL, product_name VARCHAR(255), brand VARCHAR(100),
                list_price DECIMAL(18,2), rating DECIMAL(5,2), stock_quantity BIGINT,
                CONSTRAINT fk_dim_products_category FOREIGN KEY (category_key)
                    REFERENCES data_warehouse.dim_categories(category_key)
            )
        """)
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS data_warehouse.dim_date (
                date_key INT PRIMARY KEY, calendar_date DATE NOT NULL UNIQUE,
                day_of_month TINYINT NOT NULL, month_number TINYINT NOT NULL,
                month_name VARCHAR(12) NOT NULL, quarter_number TINYINT NOT NULL,
                year_number SMALLINT NOT NULL, day_name VARCHAR(12) NOT NULL
            )
        """)
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS data_warehouse.fact_sales (
                sales_key BIGINT AUTO_INCREMENT PRIMARY KEY,
                source_line_key VARCHAR(64) NOT NULL UNIQUE,
                cart_id BIGINT NOT NULL, user_key BIGINT NULL, product_key BIGINT NULL,
                category_key INT NULL, date_key INT NOT NULL, quantity BIGINT NOT NULL,
                unit_price DECIMAL(18,2), gross_amount DECIMAL(18,2),
                discount_percentage DECIMAL(9,4), discount_amount DECIMAL(18,2),
                net_amount DECIMAL(18,2),
                CONSTRAINT fk_fact_sales_user FOREIGN KEY (user_key)
                    REFERENCES data_warehouse.dim_users(user_key),
                CONSTRAINT fk_fact_sales_product FOREIGN KEY (product_key)
                    REFERENCES data_warehouse.dim_products(product_key),
                CONSTRAINT fk_fact_sales_category FOREIGN KEY (category_key)
                    REFERENCES data_warehouse.dim_categories(category_key),
                CONSTRAINT fk_fact_sales_date FOREIGN KEY (date_key)
                    REFERENCES data_warehouse.dim_date(date_key)
            )
        """)

        cursor.execute("""
            INSERT INTO data_warehouse.dim_categories (category_name)
            SELECT DISTINCT category FROM dummyjson_products
            WHERE category IS NOT NULL AND category <> ''
            ON DUPLICATE KEY UPDATE category_name = VALUES(category_name)
        """)
        cursor.execute("""
            INSERT INTO data_warehouse.dim_users
                (source_user_id, full_name, email, gender, age, city, state, country)
            SELECT id, CONCAT_WS(' ', first_name, last_name), email, gender, age,
                   address_city, address_state, address_country
            FROM dummyjson_users
            ON DUPLICATE KEY UPDATE full_name=VALUES(full_name), email=VALUES(email),
                gender=VALUES(gender), age=VALUES(age), city=VALUES(city),
                state=VALUES(state), country=VALUES(country)
        """)
        cursor.execute("""
            INSERT INTO data_warehouse.dim_products
                (source_product_id, category_key, product_name, brand, list_price, rating, stock_quantity)
            SELECT p.id, c.category_key, p.title, p.brand, p.price, p.rating, p.stock
            FROM dummyjson_products p
            LEFT JOIN data_warehouse.dim_categories c ON c.category_name = p.category
            ON DUPLICATE KEY UPDATE category_key=VALUES(category_key), product_name=VALUES(product_name),
                brand=VALUES(brand), list_price=VALUES(list_price), rating=VALUES(rating),
                stock_quantity=VALUES(stock_quantity)
        """)
        cursor.execute("""
            INSERT INTO data_warehouse.dim_date
                (date_key, calendar_date, day_of_month, month_number, month_name,
                 quarter_number, year_number, day_name)
            SELECT DATE_FORMAT(CURDATE(), '%Y%m%d'), CURDATE(), DAY(CURDATE()), MONTH(CURDATE()),
                   MONTHNAME(CURDATE()), QUARTER(CURDATE()), YEAR(CURDATE()), DAYNAME(CURDATE())
            ON DUPLICATE KEY UPDATE calendar_date=VALUES(calendar_date)
        """)
        cursor.execute("DELETE FROM data_warehouse.fact_sales")
        cursor.execute("""
            INSERT INTO data_warehouse.fact_sales
                (source_line_key, cart_id, user_key, product_key, category_key, date_key,
                 quantity, unit_price, gross_amount, discount_percentage, discount_amount, net_amount)
            SELECT cp.row_key, c.id, u.user_key, p.product_key, p.category_key,
                   DATE_FORMAT(CURDATE(), '%Y%m%d'), cp.quantity, cp.price, cp.total,
                   cp.discount_percentage, cp.total - cp.discounted_total, cp.discounted_total
            FROM dummyjson_carts_products cp
            JOIN dummyjson_carts c ON c.id = cp.parent_id
            LEFT JOIN data_warehouse.dim_users u ON u.source_user_id = c.user_id
            LEFT JOIN data_warehouse.dim_products p ON p.source_product_id = cp.id
        """)
        cursor.execute("DROP VIEW IF EXISTS data_warehouse.vw_summary")
        cursor.execute("""
            CREATE VIEW data_warehouse.vw_summary AS
            SELECT
                COUNT(DISTINCT cart_id) AS total_orders,
                COUNT(DISTINCT user_key) AS unique_customers,
                COALESCE(SUM(quantity), 0) AS total_units_sold,
                ROUND(COALESCE(SUM(net_amount), 0), 2) AS net_revenue,
                ROUND(COALESCE(SUM(net_amount) / NULLIF(COUNT(DISTINCT cart_id), 0), 0), 2)
                    AS average_order_value
            FROM data_warehouse.fact_sales
        """)
        connection.commit()
    finally:
        connection.close()


def _column_name(name: str) -> str:
    """Return a MySQL-safe, readable name for a source field."""
    return re.sub(r"[^a-z0-9_]+", "_", re.sub(r"([a-z0-9])([A-Z])", r"\1_\2", name).lower()).strip("_")


def _flatten_record(record: dict[str, Any], prefix: str = "") -> tuple[dict[str, Any], dict[str, list[Any]]]:
    """Flatten objects into columns and retain repeated values for child tables.

    No source object is serialized into a JSON/payload column.  Scalar values
    become columns and every list is written to its own related table.
    """
    columns: dict[str, Any] = {}
    collections: dict[str, list[Any]] = {}
    for key, value in record.items():
        name = _column_name(f"{prefix}_{key}" if prefix else key)
        if isinstance(value, dict):
            nested_columns, nested_collections = _flatten_record(value, name)
            columns.update(nested_columns)
            collections.update(nested_collections)
        elif isinstance(value, list):
            collections[name] = value
        else:
            columns[name] = value
    return columns, collections


def _sql_type(values: list[Any]) -> str:
    non_null = [value for value in values if value is not None]
    if non_null and all(isinstance(value, bool) for value in non_null):
        return "BOOLEAN"
    if non_null and all(isinstance(value, int) and not isinstance(value, bool) for value in non_null):
        return "BIGINT"
    if non_null and all(isinstance(value, (int, float)) and not isinstance(value, bool) for value in non_null):
        return "DECIMAL(18,6)"
    return "TEXT"


def _ensure_columns(cursor: Any, table_name: str, rows: list[dict[str, Any]], primary_key: str) -> list[str]:
    columns = sorted({key for row in rows for key in row if key != primary_key})
    primary_type = "VARCHAR(64)" if any(isinstance(row[primary_key], str) for row in rows) else "BIGINT"
    cursor.execute(f"CREATE TABLE IF NOT EXISTS `{table_name}` (`{primary_key}` {primary_type} NOT NULL, PRIMARY KEY (`{primary_key}`))")
    cursor.execute(f"SHOW COLUMNS FROM `{table_name}`")
    existing = {row[0] for row in cursor.fetchall()}
    for column in columns:
        if column not in existing:
            values = [row.get(column) for row in rows]
            cursor.execute(f"ALTER TABLE `{table_name}` ADD COLUMN `{column}` {_sql_type(values)} NULL")
    return columns


def _upsert_rows(cursor: Any, table_name: str, rows: list[dict[str, Any]], primary_key: str) -> None:
    if not rows:
        return
    columns = _ensure_columns(cursor, table_name, rows, primary_key)
    insert_columns = [primary_key, *columns]
    for row in rows:
        for column in columns:
            row.setdefault(column, None)
    quoted_columns = ", ".join(f"`{column}`" for column in insert_columns)
    placeholders = ", ".join(f"%({column})s" for column in insert_columns)
    updates = ", ".join(f"`{column}`=VALUES(`{column}`)" for column in columns)
    duplicate_clause = f" ON DUPLICATE KEY UPDATE {updates}" if updates else ""
    cursor.executemany(f"INSERT INTO `{table_name}` ({quoted_columns}) VALUES ({placeholders}){duplicate_clause}", rows)


def _add_child_foreign_key(cursor: Any, child_table: str, parent_table: str) -> None:
    """Link a generated child table to its source record when first created."""
    constraint_name = f"fk_{child_table}_parent"
    cursor.execute(
        "SELECT COUNT(*) FROM information_schema.TABLE_CONSTRAINTS "
        "WHERE CONSTRAINT_SCHEMA = DATABASE() AND TABLE_NAME = %s "
        "AND CONSTRAINT_NAME = %s",
        (child_table, constraint_name),
    )
    if cursor.fetchone()[0] == 0:
        cursor.execute(
            f"ALTER TABLE `{child_table}` ADD CONSTRAINT `{constraint_name}` "
            f"FOREIGN KEY (`parent_id`) REFERENCES `{parent_table}` (`id`)"
        )


def load_resource_records(resource: str, records: list[dict[str, Any]]) -> int:
    """Load each API resource into flat relational MySQL tables, never a JSON payload."""
    # Keep a stable, discoverable table name for Superset and data-quality SQL.
    table_name = f"dummyjson_{resource}"
    if not resource.replace("_", "").isalnum() or not records:
        return 0

    rows: list[dict[str, Any]] = []
    child_rows: dict[str, list[dict[str, Any]]] = {}
    for record in records:
        try:
            record_id = int(record["id"])
        except (KeyError, TypeError, ValueError):
            continue
        row, collections = _flatten_record(record)
        row["id"] = record_id
        rows.append(row)
        for collection_name, items in collections.items():
            child_table = f"{table_name}_{collection_name}"
            for item_index, item in enumerate(items):
                item_columns, _ = _flatten_record(item) if isinstance(item, dict) else ({"value": item}, {})
                child_rows.setdefault(child_table, []).append({"row_key": f"{record_id}:{item_index}", "parent_id": record_id, "item_index": item_index, **item_columns})
    if not rows:
        return 0

    connection = connect_to_mysql()
    try:
        cursor = connection.cursor()
        _upsert_rows(cursor, table_name, rows, "id")
        for child_table, collection_rows in child_rows.items():
            _upsert_rows(cursor, child_table, collection_rows, "row_key")
            _add_child_foreign_key(cursor, child_table, table_name)
        connection.commit()
        return len(rows)
    finally:
        connection.close()
