# DummyJSON Data Engineering Pipeline

An end-to-end local data engineering project that collects public data from
[DummyJSON](https://dummyjson.com), stores it in MySQL, validates data quality,
and makes it available for exploration in Apache Superset. Apache Airflow
orchestrates the scheduled pipeline.

## What the project does

The `user_analytics` Airflow DAG runs daily and performs the following flow:

```text
DummyJSON API -> Extract -> Transform -> Data quality checks -> JSON audit snapshots -> MySQL -> Superset
```

1. Fetches all records from the public DummyJSON resources: `products`,
   `carts`, `recipes`, `users`, `posts`, `comments`, `todos`, and `quotes`.
2. Cleans product data and validates all source and transformed data before loading.
3. Saves raw API responses as timestamped JSON audit files.
4. Loads every resource into a dedicated MySQL table.
5. Maintains a typed `products` table for analytics.
6. Exposes the MySQL data in Superset for SQL queries, charts, and dashboards.

## Architecture

| Component | Responsibility |
| --- | --- |
| DummyJSON | Public REST API data source |
| Python | Extraction, transformation, loading, and validation logic |
| MySQL | Pipeline metadata and analytics storage |
| Apache Airflow | Daily workflow scheduling and orchestration |
| Apache Superset | Local data exploration and visualization |
| Docker Compose | Local multi-container environment |

## Data stored in MySQL

The pipeline loads source fields into individual relational MySQL columns, not
into a JSON `payload` column. Base tables use the `dummyjson_` prefix; repeated
fields such as cart products and product reviews are placed in child tables and
join back to the base table through `parent_id`.

- `dummyjson_products`
- `dummyjson_carts` and `dummyjson_carts_products`
- `dummyjson_recipes`, `dummyjson_users`, `dummyjson_posts`, `dummyjson_comments`, `dummyjson_todos`, and `dummyjson_quotes`

It also maintains:

- `products` — cleaned, typed product data for analytics
- `etl_runs` — pipeline run status and record counts
- `api_responses` — API extraction audit details

Airflow metadata is stored separately in the `airflow_metadata` database.

## Analytics warehouse

Every successful pipeline run refreshes the `data_warehouse` schema. It contains
a star schema built from the relational DummyJSON tables:

- `dim_users`, `dim_products`, `dim_categories`, and `dim_date`
- `fact_sales` at one cart-product line per row
- `vw_summary`, a dashboard-ready view with total orders, unique customers,
  units sold, net revenue, and average order value

In Superset, select `data_warehouse` as the schema and add `vw_summary` for KPI
cards or `fact_sales` with the dimensions for detailed charts.

## Run locally

Prerequisites: Docker Desktop with Docker Compose enabled.

```powershell
docker compose up --build -d
```

Airflow's DAG and pipeline source are baked into its image to avoid file I/O
instability from Windows OneDrive bind mounts. After changing `src/` or `dags/`,
rebuild the Airflow services:

```powershell
docker compose up --build -d airflow-scheduler airflow-local
```

After startup:

- Airflow: `http://localhost:8080`
- Superset: `http://localhost:8088`
- MySQL: `127.0.0.1:3307`

Before starting the services, copy `.env.example` to `.env` and replace the
placeholder values with local credentials. The `.env` file is excluded from Git
and must never be committed.

To run only the pipeline manually:

```powershell
docker compose --profile manual run --rm pipeline
```

To start only Superset:

```powershell
docker compose up --build -d superset
```

## Data quality checks

Before each load, the pipeline verifies that:

- Every extracted DummyJSON resource contains records
- The cleaned `products` dataset contains records
- Product IDs are unique
- Product titles are present
- Price and stock are non-negative
- Ratings remain in the supported range

## Project logs and audit files

- `logs/app.log` — pipeline start, per-resource record counts, and completion status
- `logs/data_quality.log` — total record count and PASSED/FAILED result for each quality run
- `data/raw_data/` — timestamped raw API snapshots
- `data/processed_data/` — cleaned product snapshots

Only the newest snapshots are retained to control local disk usage. Airflow's
internal scheduler and task logs stay inside the containers, keeping the host
log directory focused on project logs.

## Project structure

```text
├── dags/                 # Airflow DAG definitions
├── src/
│   ├── extract/          # DummyJSON API client
│   ├── transform/        # Product cleaning logic
│   ├── load/             # MySQL loaders and audit records
│   ├── data_quality/     # Post-load validations
│   └── utils/            # Database and logging helpers
├── docker/               # Airflow and MySQL container configuration
├── superset/             # Superset image and initialization scripts
├── data/                 # Local JSON audit snapshots
└── docker-compose.yml    # Local service orchestration
```
