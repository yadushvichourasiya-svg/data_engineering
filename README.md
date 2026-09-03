# DummyJSON Data Engineering Pipeline

An end-to-end local data engineering project that collects public data from
[DummyJSON](https://dummyjson.com), stores it in MySQL, validates data quality,
and makes it available for exploration in Apache Superset. Apache Airflow
orchestrates the scheduled pipeline.

## What the project does

The `user_analytics` Airflow DAG runs daily and performs the following flow:

```text
DummyJSON API -> Extract -> JSON audit snapshots -> MySQL -> Data quality checks -> Superset
```

1. Fetches all records from the public DummyJSON resources: `products`,
   `carts`, `recipes`, `users`, `posts`, `comments`, `todos`, and `quotes`.
2. Saves raw API responses as timestamped JSON audit files.
3. Loads every resource into a dedicated MySQL table.
4. Cleans product data and maintains a typed `products` table for analytics.
5. Runs post-load data quality checks and records the result in concise log files.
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

The pipeline creates the following source-resource tables, each with the full
original API record in a `payload` JSON column:

- `dummyjson_products`
- `dummyjson_carts`
- `dummyjson_recipes`
- `dummyjson_users`
- `dummyjson_posts`
- `dummyjson_comments`
- `dummyjson_todos`
- `dummyjson_quotes`

It also maintains:

- `products` — cleaned, typed product data for analytics
- `etl_runs` — pipeline run status and record counts
- `api_responses` — API extraction audit details

Airflow metadata is stored separately in the `airflow_metadata` database.

## Run locally

Prerequisites: Docker Desktop with Docker Compose enabled.

```powershell
docker compose up --build -d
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

After each load, the pipeline verifies that:

- Every configured DummyJSON resource table contains records
- The typed `products` table contains records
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
