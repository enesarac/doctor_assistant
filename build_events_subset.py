from __future__ import annotations

import argparse
import csv
import sqlite3
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Optional


@dataclass(frozen=True)
class Inputs:
    anadata_glob: str
    lab_glob: str
    rx_glob: str


def open_text_file(path: Path):
    return path.open("r", encoding="utf-8", errors="replace", newline="")


def parse_dt(raw: str) -> Optional[str]:
    s = (raw or "").strip()
    if not s:
        return None
    try:
        iso = s.replace(" ", "T", 1)
        d = datetime.fromisoformat(iso)
        # Guard against obviously-invalid sentinel dates that can pollute min/max.
        if d.year < 1950:
            return None
        return d.isoformat(sep=" ")
    except Exception:
        return None


def safe_float(raw: str) -> Optional[float]:
    s = (raw or "").strip()
    if not s:
        return None
    s = s.replace(",", ".")
    try:
        return float(s)
    except Exception:
        return None


def iter_files(data_dir: Path, file_glob: str) -> list[Path]:
    return sorted(data_dir.glob(file_glob))


def create_schema(conn: sqlite3.Connection) -> None:
    conn.execute("PRAGMA journal_mode=WAL;")
    conn.execute("PRAGMA synchronous=NORMAL;")
    conn.execute("PRAGMA temp_store=MEMORY;")
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS events (
          id          INTEGER PRIMARY KEY,
          patient_id  TEXT NOT NULL,
          event_time  TEXT NOT NULL,
          event_type  TEXT NOT NULL,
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
    conn.execute("CREATE INDEX IF NOT EXISTS idx_events_patient_time ON events(patient_id, event_time);")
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


def collect_patient_ids(dx_files: list[Path], target_n: int) -> set[str]:
    cohort: set[str] = set()
    for path in dx_files:
        with open_text_file(path) as f:
            reader = csv.DictReader(f)
            for row in reader:
                pid = (row.get("HASTA_ID") or "").strip()
                t = parse_dt(row.get("TANITARIH") or "")
                code = (row.get("TANIKODU") or "").strip()
                if not pid or not code or t is None:
                    continue
                cohort.add(pid)
                if len(cohort) >= target_n:
                    return cohort
    return cohort


def build_events_filtered(
    *,
    conn: sqlite3.Connection,
    cohort: set[str],
    dx_files: list[Path],
    lab_files: list[Path],
    rx_files: list[Path],
) -> None:
    batch: list[tuple] = []

    def flush():
        nonlocal batch
        if batch:
            insert_many(conn, batch)
            conn.commit()
            batch.clear()

    # DX
    for path in dx_files:
        with open_text_file(path) as f:
            reader = csv.DictReader(f)
            for row in reader:
                pid = (row.get("HASTA_ID") or "").strip()
                if pid not in cohort:
                    continue
                code = (row.get("TANIKODU") or "").strip()
                t = parse_dt(row.get("TANITARIH") or "")
                if not pid or not code or t is None:
                    continue
                batch.append((pid, t, "DX", code, None, None, None, None, None, str(path)))
                if len(batch) >= 50_000:
                    flush()
    flush()

    # LAB
    for path in lab_files:
        with open_text_file(path) as f:
            reader = csv.DictReader(f)
            for row in reader:
                pid = (row.get("HASTA_ID") or "").strip()
                if pid not in cohort:
                    continue
                code = (row.get("SUB_CODE") or "").strip()
                t = parse_dt(row.get("REP_DATE") or "")
                if not pid or not code or t is None:
                    continue
                raw = (row.get("RESULT") or "").strip()
                val = safe_float(raw)
                txt = None if val is not None else (raw or None)
                unit = (row.get("UNIT") or "").strip() or None
                refmin = (row.get("REFMIN") or "").strip() or None
                refmax = (row.get("REFMAX") or "").strip() or None
                batch.append((pid, t, "LAB", code, val, txt, unit, refmin, refmax, str(path)))
                if len(batch) >= 50_000:
                    flush()
    flush()

    # RX
    for path in rx_files:
        with open_text_file(path) as f:
            reader = csv.DictReader(f)
            for row in reader:
                pid = (row.get("HASTA_ID") or "").strip()
                if pid not in cohort:
                    continue
                code = (
                    (row.get("İlaç Adı") or row.get("Ilac Adı") or row.get("ILAC_ADI") or "")
                    .strip()
                )
                t = parse_dt(row.get("RECETE_TARIH") or "")
                if not pid or not code or t is None:
                    continue
                batch.append((pid, t, "RX", code, None, None, None, None, None, str(path)))
                if len(batch) >= 50_000:
                    flush()
    flush()


def main() -> None:
    ap = argparse.ArgumentParser(description="Build a cohort-filtered events SQLite DB from full Check-Up data.")
    ap.add_argument("--patients", type=int, default=20000, help="How many unique patients to include in the cohort.")
    ap.add_argument("--out", default="events_subset.sqlite3")
    args = ap.parse_args()

    base = Path("Check-Up - Data")
    inputs = Inputs(
        anadata_glob="Check_Up_Anadata/Anadata_*.csv",
        lab_glob="Check_Up_Lab/lab_*.csv",
        rx_glob="Check_Up_Recete/prescriptions_*.csv",
    )
    dx_files = iter_files(base, inputs.anadata_glob)
    lab_files = iter_files(base, inputs.lab_glob)
    rx_files = iter_files(base, inputs.rx_glob)
    if not dx_files or not lab_files or not rx_files:
        raise SystemExit("Girdi dosyaları bulunamadı (Check-Up - Data altında bekleniyordu).")

    cohort = collect_patient_ids(dx_files, args.patients)
    print("cohort_patients:", len(cohort))

    out_path = Path(args.out)
    if out_path.exists():
        out_path.unlink()

    conn = sqlite3.connect(out_path)
    try:
        create_schema(conn)
        build_events_filtered(conn=conn, cohort=cohort, dx_files=dx_files, lab_files=lab_files, rx_files=rx_files)
    finally:
        conn.close()

    print("done:", out_path.resolve())


if __name__ == "__main__":
    main()
