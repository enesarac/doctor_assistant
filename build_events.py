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

    # Common case: "YYYY-MM-DD HH:MM:SS"
    try:
        iso = s.replace(" ", "T", 1)
        d = datetime.fromisoformat(iso)
        if d.year < 1950:
            return None
        return d.isoformat(sep=" ")
    except Exception:
        pass

    # Fallbacks (rare)
    for fmt in ("%Y-%m-%d", "%d.%m.%Y", "%d/%m/%Y"):
        try:
            return datetime.strptime(s, fmt).isoformat(sep=" ")
        except Exception:
            continue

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


def build_dx_events(
    *,
    conn: sqlite3.Connection,
    files: list[Path],
    limit_rows_per_file: Optional[int],
) -> tuple[dict[str, int], dict[str, list[str]]]:
    stats = {"rows_seen": 0, "rows_written": 0, "bad_date": 0, "missing_key": 0}
    examples: dict[str, list[str]] = {"bad_date": [], "missing_key": []}
    batch: list[tuple] = []

    for path in files:
        with open_text_file(path) as f:
            reader = csv.DictReader(f)
            for i, row in enumerate(reader):
                stats["rows_seen"] += 1
                if limit_rows_per_file is not None and i >= limit_rows_per_file:
                    break

                patient_id = (row.get("HASTA_ID") or "").strip()
                code = (row.get("TANIKODU") or "").strip()
                event_time = parse_dt(row.get("EPISODE_TARIH") or "")
                if not patient_id or not code:
                    stats["missing_key"] += 1
                    if len(examples["missing_key"]) < 5:
                        examples["missing_key"].append(f"{path.name}: HASTA_ID='{patient_id}' TANIKODU='{code}'")
                    continue
                if event_time is None:
                    stats["bad_date"] += 1
                    if len(examples["bad_date"]) < 5:
                        examples["bad_date"].append(
                            f"{path.name}: EPISODE_TARIH='{(row.get('EPISODE_TARIH') or '').strip()}'",
                        )
                    continue

                batch.append(
                    (
                        patient_id,
                        event_time,
                        "DX",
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

    return stats, examples


def build_lab_events(
    *,
    conn: sqlite3.Connection,
    files: list[Path],
    limit_rows_per_file: Optional[int],
) -> tuple[dict[str, int], dict[str, list[str]]]:
    stats = {"rows_seen": 0, "rows_written": 0, "bad_date": 0, "missing_key": 0}
    examples: dict[str, list[str]] = {"bad_date": [], "missing_key": []}
    batch: list[tuple] = []

    for path in files:
        with open_text_file(path) as f:
            reader = csv.DictReader(f)
            for i, row in enumerate(reader):
                stats["rows_seen"] += 1
                if limit_rows_per_file is not None and i >= limit_rows_per_file:
                    break

                patient_id = (row.get("HASTA_ID") or "").strip()
                code = (row.get("SUB_CODE") or "").strip()
                event_time = parse_dt(row.get("REP_DATE") or "")
                if not patient_id or not code:
                    stats["missing_key"] += 1
                    if len(examples["missing_key"]) < 5:
                        examples["missing_key"].append(f"{path.name}: HASTA_ID='{patient_id}' SUB_CODE='{code}'")
                    continue
                if event_time is None:
                    stats["bad_date"] += 1
                    if len(examples["bad_date"]) < 5:
                        examples["bad_date"].append(f"{path.name}: REP_DATE='{(row.get('REP_DATE') or '').strip()}'")
                    continue

                raw_result = (row.get("RESULT") or "").strip()
                value_num = safe_float(raw_result)
                value_text = None if value_num is not None else (raw_result or None)
                unit = (row.get("UNIT") or "").strip() or None
                refmin = (row.get("REFMIN") or "").strip() or None
                refmax = (row.get("REFMAX") or "").strip() or None

                batch.append(
                    (
                        patient_id,
                        event_time,
                        "LAB",
                        code,
                        value_num,
                        value_text,
                        unit,
                        refmin,
                        refmax,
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

    return stats, examples


def build_rx_events(
    *,
    conn: sqlite3.Connection,
    files: list[Path],
    limit_rows_per_file: Optional[int],
) -> tuple[dict[str, int], dict[str, list[str]]]:
    stats = {"rows_seen": 0, "rows_written": 0, "bad_date": 0, "missing_key": 0}
    examples: dict[str, list[str]] = {"bad_date": [], "missing_key": []}
    batch: list[tuple] = []

    for path in files:
        with open_text_file(path) as f:
            reader = csv.DictReader(f)
            for i, row in enumerate(reader):
                stats["rows_seen"] += 1
                if limit_rows_per_file is not None and i >= limit_rows_per_file:
                    break

                patient_id = (row.get("HASTA_ID") or "").strip()
                code = (
                    (row.get("İlaç Adı") or row.get("Ilac Adı") or row.get("ILAC_ADI") or "")
                    .strip()
                )
                event_time = parse_dt(row.get("RECETE_TARIH") or "")
                if not patient_id or not code:
                    stats["missing_key"] += 1
                    if len(examples["missing_key"]) < 5:
                        examples["missing_key"].append(f"{path.name}: HASTA_ID='{patient_id}' İlaç Adı='{code}'")
                    continue
                if event_time is None:
                    stats["bad_date"] += 1
                    if len(examples["bad_date"]) < 5:
                        examples["bad_date"].append(
                            f"{path.name}: RECETE_TARIH='{(row.get('RECETE_TARIH') or '').strip()}'",
                        )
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

    return stats, examples


def main() -> None:
    ap = argparse.ArgumentParser(description="Build a unified events SQLite DB from DX/LAB/RX CSVs.")
    ap.add_argument(
        "--dataset",
        choices=["ex", "full"],
        default="ex",
        help="Use the small Ex - Data dataset or the full Check-Up - Data dataset.",
    )
    ap.add_argument(
        "--out",
        default=None,
        help="Output sqlite path (default: events_<dataset>.sqlite3 in project root).",
    )
    ap.add_argument(
        "--limit-rows-per-file",
        type=int,
        default=None,
        help="Debug only: limit rows read from each CSV file.",
    )
    ap.add_argument(
        "--show-examples",
        action="store_true",
        help="Print a few examples of skipped rows (missing key / bad date).",
    )
    args = ap.parse_args()

    if args.dataset == "ex":
        base = Path("Ex - Data")
        inputs = Inputs(
            anadata_glob="Ex_Anadata/ex_anadata_*.csv",
            lab_glob="Ex_Lab/ex_lab_*.csv",
            rx_glob="Ex_Recete/ex_recete_*.csv",
        )
    else:
        base = Path("Check-Up - Data")
        inputs = Inputs(
            anadata_glob="Check_Up_Anadata/Anadata_*.csv",
            lab_glob="Check_Up_Lab/lab_*.csv",
            rx_glob="Check_Up_Recete/prescriptions_*.csv",
        )

    out_path = Path(args.out) if args.out else Path(f"events_{args.dataset}.sqlite3")
    if out_path.exists():
        out_path.unlink()

    dx_files = iter_files(base, inputs.anadata_glob)
    lab_files = iter_files(base, inputs.lab_glob)
    rx_files = iter_files(base, inputs.rx_glob)
    if not dx_files:
        raise SystemExit(f"DX CSV bulunamadı: {base} içinde {inputs.anadata_glob}")
    if not lab_files:
        raise SystemExit(f"LAB CSV bulunamadı: {base} içinde {inputs.lab_glob}")
    if not rx_files:
        raise SystemExit(f"RX CSV bulunamadı: {base} içinde {inputs.rx_glob}")

    conn = sqlite3.connect(out_path)
    try:
        create_schema(conn)
        dx_stats, dx_examples = build_dx_events(
            conn=conn,
            files=dx_files,
            limit_rows_per_file=args.limit_rows_per_file,
        )
        lab_stats, lab_examples = build_lab_events(
            conn=conn,
            files=lab_files,
            limit_rows_per_file=args.limit_rows_per_file,
        )
        rx_stats, rx_examples = build_rx_events(
            conn=conn,
            files=rx_files,
            limit_rows_per_file=args.limit_rows_per_file,
        )
    finally:
        conn.close()

    print(f"Tamamlandı: {out_path.resolve()}")
    print(f"DX files: {len(dx_files)} stats: {dx_stats}")
    print(f"LAB files: {len(lab_files)} stats: {lab_stats}")
    print(f"RX files: {len(rx_files)} stats: {rx_stats}")
    if args.show_examples:
        print("\nDX examples:", dx_examples)
        print("\nLAB examples:", lab_examples)
        print("\nRX examples:", rx_examples)


if __name__ == "__main__":
    main()
