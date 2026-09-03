"""MySQL connection helper."""

import os
import time

import mysql.connector
from mysql.connector import Error


def connect_to_mysql():
    """Connect to MySQL, retrying while the container becomes ready."""
    settings = {
        "host": os.getenv("MYSQL_HOST", "127.0.0.1"),
        "port": int(os.getenv("MYSQL_PORT", "3307")),
        "user": os.getenv("MYSQL_USER", "data_engineer"),
        "password": os.getenv("MYSQL_PASSWORD", "root"),
        "database": os.getenv("MYSQL_DATABASE", "data_engineer"),
    }
    for attempt in range(1, 11):
        try:
            return mysql.connector.connect(**settings)
        except Error:
            if attempt == 10:
                raise
            time.sleep(3)
