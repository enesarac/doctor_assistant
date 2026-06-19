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


def main() -> None:
    ap = argparse.ArgumentParser(description="Build a compact DX-at-visit DB from Anadata (EPISODE_TARIH, TANIKODU).")
    ap.add_argument("--anadata-dir", default="Check-Up - Data/Check_Up_Anadata")
    ap.add_argument("--glob", default="Anadata_*.csv")
    ap.add_argument("--out", default="dx_visit_full.sqlite3")
    ap.add_argument("--limit-rows-per-file", type=int, default=None)
    args = ap.parse_args()

    anadata_dir = Path(args.anadata_dir)
    files = iter_files(anadata_dir, args.glob)
    if not files:
        raise SystemExit(f"Anadata CSV bulunamadı: {anadata_dir} içinde {args.glob}")

    out_path = Path(args.out)
    if out_path.exists():
        out_path.unlink()

    con = sqlite3.connect(out_path)
    try:
        con.execute("PRAGMA journal_mode=WAL;")
        con.execute("PRAGMA synchronous=NORMAL;")
        con.execute(
            """
            CREATE TABLE IF NOT EXISTS dx_visit (
              patient_id TEXT NOT NULL,
              event_time TEXT NOT NULL,
              diag_code  TEXT NOT NULL,
              PRIMARY KEY (patient_id, event_time, diag_code)
            );
            """,
        )
        con.execute("CREATE INDEX IF NOT EXISTS idx_dxv_patient_time ON dx_visit(patient_id, event_time);")
        con.execute("CREATE INDEX IF NOT EXISTS idx_dxv_code_time ON dx_visit(diag_code, event_time);")
        con.commit()

        insert_sql = "INSERT OR IGNORE INTO dx_visit (patient_id, event_time, diag_code) VALUES (?, ?, ?);"
        batch: list[tuple[str, str, str]] = []
        stats = {"rows_seen": 0, "rows_written": 0, "bad_date": 0, "missing_key": 0}

        for path in files:
            with open_text_file(path) as f:
                reader = csv.DictReader(f)
                for i, row in enumerate(reader):
                    stats["rows_seen"] += 1
                    if args.limit_rows_per_file is not None and i >= args.limit_rows_per_file:
                        break

                    patient_id = (row.get("HASTA_ID") or "").strip()
                    diag_code = (row.get("TANIKODU") or "").strip()
                    event_time = parse_dt(row.get("EPISODE_TARIH") or "")
                    if not patient_id or not diag_code:
                        stats["missing_key"] += 1
                        continue
                    if event_time is None:
                        stats["bad_date"] += 1
                        continue

                    batch.append((patient_id, event_time, diag_code))
                    stats["rows_written"] += 1
                    if len(batch) >= 100_000:
                        con.executemany(insert_sql, batch)
                        con.commit()
                        batch.clear()

        if batch:
            con.executemany(insert_sql, batch)
            con.commit()

        print("out:", out_path.resolve())
        print("files:", len(files))
        print("stats:", stats)
        print("rows_dx_visit:", con.execute("select count(*) from dx_visit").fetchone()[0])
        print("distinct_patients:", con.execute("select count(distinct patient_id) from dx_visit").fetchone()[0])
    finally:
        con.close()


if __name__ == "__main__":
    main()

