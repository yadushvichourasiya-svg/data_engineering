#!/usr/bin/env sh
set -eu

superset db upgrade

superset fab create-admin \
  --username "$SUPERSET_ADMIN_USERNAME" \
  --firstname Admin \
  --lastname User \
  --email "$SUPERSET_ADMIN_EMAIL" \
  --password "$SUPERSET_ADMIN_PASSWORD" || true

superset init

# Register or update the project's source database for charts and SQL Lab.
superset set-database-uri \
  --database-name data_engineer \
  --uri "$SUPERSET_DATABASE_URI"
