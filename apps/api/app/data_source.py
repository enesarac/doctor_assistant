from __future__ import annotations

import os
from typing import Protocol

from .postgres_store import PostgresStore
from .store import store as demo_store


class StoreProtocol(Protocol):
    pass


postgres_store = PostgresStore()


def get_store() -> StoreProtocol:
    if os.getenv("DATABASE_URL"):
        return postgres_store
    return demo_store
