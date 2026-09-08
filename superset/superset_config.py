"""Local Superset compatibility settings."""

import pymysql

# Superset's MySQL engine spec imports MySQLdb while reading chart results.
# PyMySQL exposes the same module interface without a native compiler toolchain.
pymysql.install_as_MySQLdb()
