from __future__ import annotations

import argparse
import csv
import sqlite3
from datetime import datetime
from pathlib import Path
from typing import Optional


def open_text_file(path: Path):
    return path.open("r", encoding="utf-8", errors="replace", newline="")


def parse_dt(raw: str) -> Optional[str]:
    s = (raw or "").strip()
    if not s:
        return None
    try:
        iso = s.replace(" ", "T", 1)
        d = datetime.fromisoformat(iso)
        if d.year < 1950:
            return None
        return d.isoformat(sep=" ")
    except Exception:
        return None


def iter_files(data_dir: Path, file_glob: str) -> list[Path]:
    return sorted(data_dir.glob(file_glob))


def ensure_schema(conn: sqlite3.Connection) -> None:
    conn.execute("PRAGMA journal_mode=WAL;")
    conn.execute("PRAGMA synchronous=NORMAL;")
    conn.execute("PRAGMA temp_store=MEMORY;")
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS events (
          id          INTEGER PRIMARY KEY,
          patient_id  TEXT NOT NULL,
          event_time  TEXT NOT NULL,
          event_type  TEXT NOT NULL,  -- DX, LAB, RX
          code        TEXT NOT NULL,
          value_num   REAL NULL,
          value_text  TEXT NULL,
          unit        TEXT NULL,
          refmin      TEXT NULL,
          refmax      TEXT NULL,
          source_file TEXT NOT NULL
        );
        """,
    )
    conn.execute(
        "CREATE INDEX IF NOT EXISTS idx_events_patient_time ON events(patient_id, event_time);",
    )
    conn.execute(
        "CREATE INDEX IF NOT EXISTS idx_events_type_code ON events(event_type, code);",
    )
    conn.commit()


def insert_many(conn: sqlite3.Connection, rows: list[tuple]) -> None:
    conn.executemany(
        """
        INSERT INTO events (
          patient_id, event_time, event_type, code,
          value_num, value_text, unit, refmin, refmax, source_file
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?);
        """,
        rows,
    )


def main() -> None:
    ap = argparse.ArgumentParser(description="Append RX rows into an existing events SQLite DB.")
    ap.add_argument("--db", default="events_full.sqlite3")
    ap.add_argument(
        "--rx-dir",
        default="Check-Up - Data/Check_Up_Recete",
        help="Folder containing prescriptions_*.csv",
    )
    ap.add_argument("--glob", default="prescriptions_*.csv")
    ap.add_argument("--limit-files", type=int, default=None, help="Debug: only process first N files.")
    ap.add_argument("--limit-rows-per-file", type=int, default=None, help="Debug: only process first N rows per file.")
    args = ap.parse_args()

    db_path = Path(args.db)
    rx_dir = Path(args.rx_dir)
    rx_files = iter_files(rx_dir, args.glob)
    if args.limit_files is not None:
        rx_files = rx_files[: args.limit_files]
    if not rx_files:
        raise SystemExit(f"RX CSV bulunamadı: {rx_dir} içinde {args.glob}")

    conn = sqlite3.connect(db_path)
    try:
        ensure_schema(conn)
        batch: list[tuple] = []
        stats = {"rows_seen": 0, "rows_written": 0, "bad_date": 0, "missing_key": 0}

        for path in rx_files:
            with open_text_file(path) as f:
                reader = csv.DictReader(f)
                for i, row in enumerate(reader):
                    stats["rows_seen"] += 1
                    if args.limit_rows_per_file is not None and i >= args.limit_rows_per_file:
                        break

                    patient_id = (row.get("HASTA_ID") or "").strip()
                    code = (
                        (row.get("İlaç Adı") or row.get("Ilac Adı") or row.get("ILAC_ADI") or "")
                        .strip()
                    )
                    event_time = parse_dt(row.get("RECETE_TARIH") or "")
                    if not patient_id or not code:
                        stats["missing_key"] += 1
                        continue
                    if event_time is None:
                        stats["bad_date"] += 1
                        continue

                    batch.append(
                        (
                            patient_id,
                            event_time,
                            "RX",
                            code,
                            None,
                            None,
                            None,
                            None,
                            None,
                            str(path),
                        ),
                    )
                    stats["rows_written"] += 1

                    if len(batch) >= 50_000:
                        insert_many(conn, batch)
                        conn.commit()
                        batch.clear()

        if batch:
            insert_many(conn, batch)
            conn.commit()

        print("db:", db_path.resolve())
        print("rx_files:", len(rx_files))
        print("stats:", stats)
    finally:
        conn.close()


if __name__ == "__main__":
    main()

