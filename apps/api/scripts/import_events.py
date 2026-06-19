from __future__ import annotations

import argparse
import os
import sqlite3
from datetime import datetime
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

import psycopg


ISTANBUL_TZ = ZoneInfo("Europe/Istanbul")


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Import raw DX/LAB/RX events from SQLite into PostgreSQL.")
    parser.add_argument("--sqlite-db", default="events_full.sqlite3")
    parser.add_argument("--database-url", default=os.getenv("DATABASE_URL"))
    parser.add_argument("--batch-size", type=int, default=5000)
    parser.add_argument("--limit", type=int, default=None)
    parser.add_argument("--patient-id", default=None)
    parser.add_argument("--min-year", type=int, default=1950)
    return parser.parse_args()


def parse_event_time(value: str) -> datetime | None:
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    if parsed.tzinfo is None:
        return parsed.replace(tzinfo=ISTANBUL_TZ)
    return parsed


def to_float(value: Any) -> float | None:
    if value in (None, ""):
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def create_temp_table(conn: psycopg.Connection) -> None:
    conn.execute(Path("apps/api/migrations/003_events_import_dedupe.sql").read_text(encoding="utf-8"))
    conn.execute(
        """
        create temp table if not exists temp_import_events (
          patient_id text not null,
          event_time timestamptz not null,
          event_type text not null,
          code text not null,
          value_num double precision,
          value_text text,
          unit text,
          refmin double precision,
          refmax double precision
        ) on commit delete rows
        """
    )


def insert_batch(conn: psycopg.Connection, rows: list[tuple[Any, ...]]) -> int:
    if not rows:
        return 0
    with conn.cursor() as cur:
        cur.executemany(
            """
            insert into temp_import_events(patient_id, event_time, event_type, code, value_num, value_text, unit, refmin, refmax)
            values (%s, %s, %s, %s, %s, %s, %s, %s, %s)
            """,
            rows,
        )
        cur.execute(
            """
            insert into patients(patient_id, first_seen_at, last_seen_at, display_label)
            select patient_id, min(event_time), max(event_time), null
            from temp_import_events
            group by patient_id
            on conflict (patient_id) do update set
              first_seen_at = least(coalesce(patients.first_seen_at, excluded.first_seen_at), excluded.first_seen_at),
              last_seen_at = greatest(coalesce(patients.last_seen_at, excluded.last_seen_at), excluded.last_seen_at)
            """
        )
        cur.execute(
            """
            insert into events(patient_id, event_time, event_type, code, value_num, value_text, unit, refmin, refmax, source)
            select distinct patient_id, event_time, event_type, code, value_num, value_text, unit, refmin, refmax, 'imported'
            from temp_import_events source_events
            on conflict do nothing
            """
        )
        return cur.rowcount


def main() -> None:
    args = parse_args()
    if not args.database_url:
        raise SystemExit("DATABASE_URL gerekli.")
    sqlite_path = Path(args.sqlite_db)
    if not sqlite_path.exists():
        raise SystemExit(f"SQLite DB bulunamadı: {sqlite_path}")

    sqlite_conn = sqlite3.connect(sqlite_path)
    sqlite_conn.row_factory = sqlite3.Row
    last_id = 0
    read_count = 0
    skipped_count = 0
    inserted_count = 0

    with psycopg.connect(args.database_url) as pg_conn:
        create_temp_table(pg_conn)
        while True:
            remaining = None if args.limit is None else max(args.limit - read_count, 0)
            if remaining == 0:
                break
            fetch_size = min(args.batch_size, remaining) if remaining is not None else args.batch_size
            if args.patient_id:
                sqlite_rows = sqlite_conn.execute(
                    """
                    select id, patient_id, event_time, event_type, code, value_num, value_text, unit, refmin, refmax
                    from events
                    where patient_id = ? and id > ?
                    order by id
                    limit ?
                    """,
                    (args.patient_id, last_id, fetch_size),
                ).fetchall()
            else:
                sqlite_rows = sqlite_conn.execute(
                    """
                    select id, patient_id, event_time, event_type, code, value_num, value_text, unit, refmin, refmax
                    from events
                    where id > ?
                    order by id
                    limit ?
                    """,
                    (last_id, fetch_size),
                ).fetchall()
            if not sqlite_rows:
                break

            batch = []
            for row in sqlite_rows:
                last_id = row["id"]
                read_count += 1
                event_time = parse_event_time(row["event_time"])
                if event_time is None or event_time.year < args.min_year or row["event_type"] not in ("DX", "LAB", "RX"):
                    skipped_count += 1
                    continue
                code = str(row["code"]).strip() if row["code"] is not None else ""
                if not code:
                    skipped_count += 1
                    continue
                batch.append(
                    (
                        row["patient_id"],
                        event_time,
                        row["event_type"],
                        code,
                        to_float(row["value_num"]),
                        row["value_text"],
                        row["unit"],
                        to_float(row["refmin"]),
                        to_float(row["refmax"]),
                    )
                )

            inserted_count += insert_batch(pg_conn, batch)
            pg_conn.commit()
            print(f"read={read_count} inserted={inserted_count} skipped={skipped_count} last_sqlite_id={last_id}", flush=True)

    sqlite_conn.close()
    print(f"Import tamamlandı. read={read_count} inserted={inserted_count} skipped={skipped_count}")


if __name__ == "__main__":
    main()
