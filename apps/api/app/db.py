from __future__ import annotations

import os
from collections.abc import Iterator

import psycopg


def get_database_url() -> str:
    value = os.getenv("DATABASE_URL")
    if not value:
        raise RuntimeError("DATABASE_URL tanımlı değil.")
    return value


def get_connection() -> Iterator[psycopg.Connection]:
    with psycopg.connect(get_database_url()) as connection:
        yield connection
