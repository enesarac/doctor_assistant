from __future__ import annotations

import argparse
import csv
import os
import re
from collections import Counter
from datetime import datetime
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

import psycopg


ISTANBUL_TZ = ZoneInfo("Europe/Istanbul")
DEFAULT_INPUTS = ["Check-Up - Data/Check_Up_Anadata", "Ex - Data/Ex_Anadata"]
VALID_BLOOD_TYPE_RE = re.compile(r"^(A|B|AB|0) Rh[+-]$")


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Import patient age and blood type from Anadata CSV files into PostgreSQL.")
    parser.add_argument("--database-url", default=os.getenv("DATABASE_URL"))
    parser.add_argument("--input", action="append", default=None)
    parser.add_argument("--patient-id", default=None)
    parser.add_argument("--batch-size", type=int, default=10000)
    parser.add_argument("--limit-files", type=int, default=None)
    return parser.parse_args()


def iter_csv_files(inputs: list[str], limit_files: int | None) -> list[Path]:
    files: list[Path] = []
    for item in inputs:
        path = Path(item)
        if path.is_file() and path.suffix.lower() == ".csv":
            files.append(path)
        elif path.is_dir():
            files.extend(sorted(path.glob("*.csv")))
    return files[:limit_files] if limit_files else files


def open_reader(path: Path) -> tuple[Any, csv.DictReader]:
    for encoding in ("utf-8-sig", "cp1254"):
        try:
            handle = path.open("r", encoding=encoding, newline="")
            sample = handle.read(8192)
            handle.seek(0)
            dialect = csv.Sniffer().sniff(sample, delimiters=",;\t|")
            return handle, csv.DictReader(handle, dialect=dialect)
        except Exception:
            try:
                handle.close()
            except Exception:
                pass
    handle = path.open("r", encoding="utf-8", errors="replace", newline="")
    return handle, csv.DictReader(handle)


def parse_age(value: Any) -> int | None:
    if value in (None, ""):
        return None
    try:
        age = int(float(str(value).replace(",", ".").strip()))
    except ValueError:
        return None
    if 0 <= age <= 130:
        return age
    return None


def normalize_blood_type(value: Any) -> str | None:
    if value in (None, ""):
        return None
    candidates = []
    for part in str(value).split(","):
        item = " ".join(part.strip().split())
        if not item or item.lower() in {"bilinmiyor", "unknown", "yok"}:
            continue
        item = item.replace("Rh Pozitif", "Rh+").replace("RH Pozitif", "Rh+")
        item = item.replace("Rh Negatif", "Rh-").replace("RH Negatif", "Rh-")
        candidates.append(item)
    if not candidates:
        return None
    selected = Counter(candidates).most_common(1)[0][0]
    return selected if VALID_BLOOD_TYPE_RE.match(selected) else None


def parse_time(value: Any) -> datetime | None:
    if value in (None, ""):
        return None
    text = str(value).strip().replace("Z", "+00:00")
    for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d", "%d.%m.%Y %H:%M:%S", "%d.%m.%Y"):
        try:
            parsed = datetime.strptime(text, fmt)
            return parsed.replace(tzinfo=ISTANBUL_TZ)
        except ValueError:
            pass
    try:
        parsed = datetime.fromisoformat(text)
    except ValueError:
        return None
    return parsed.replace(tzinfo=ISTANBUL_TZ) if parsed.tzinfo is None else parsed


def ensure_schema(conn: psycopg.Connection) -> None:
    conn.execute(Path("apps/api/migrations/002_patient_demographics.sql").read_text(encoding="utf-8"))


def create_temp_table(conn: psycopg.Connection) -> None:
    conn.execute(
        """
        create temp table if not exists temp_patient_demographics (
          patient_id text not null,
          observed_at timestamptz not null,
          age_years smallint,
          blood_type text
        ) on commit delete rows
        """
    )


def insert_batch(conn: psycopg.Connection, rows: list[tuple[Any, ...]]) -> int:
    if not rows:
        return 0
    with conn.cursor() as cur:
        cur.executemany(
            """
            insert into temp_patient_demographics(patient_id, observed_at, age_years, blood_type)
            values (%s, %s, %s, %s)
            """,
            rows,
        )
        cur.execute(
            """
            with ranked as (
              select patient_id, observed_at, age_years, blood_type,
                     row_number() over (
                       partition by patient_id
                       order by observed_at desc, (blood_type is not null) desc, (age_years is not null) desc
                     ) as rn
              from temp_patient_demographics
            )
            update patients
            set
              age_years = case
                when patients.demographics_observed_at is null or ranked.observed_at >= patients.demographics_observed_at
                then coalesce(ranked.age_years, patients.age_years)
                else patients.age_years
              end,
              blood_type = case
                when patients.blood_type is null or patients.demographics_observed_at is null or ranked.observed_at >= patients.demographics_observed_at
                then coalesce(ranked.blood_type, patients.blood_type)
                else patients.blood_type
              end,
              demographics_observed_at = greatest(coalesce(patients.demographics_observed_at, ranked.observed_at), ranked.observed_at)
            from ranked
            where ranked.rn = 1 and patients.patient_id = ranked.patient_id
            """
        )
        return cur.rowcount


def is_valid_patient_id(value: str | None) -> bool:
    return bool(value and value.startswith("ANON_"))


def main() -> None:
    args = parse_args()
    if not args.database_url:
        raise SystemExit("DATABASE_URL gerekli.")
    inputs = args.input or DEFAULT_INPUTS
    files = iter_csv_files(inputs, args.limit_files)
    if not files:
        raise SystemExit("Import edilecek CSV bulunamadı.")

    scanned = 0
    queued = 0
    affected = 0
    batch: list[tuple[Any, ...]] = []
    with psycopg.connect(args.database_url) as conn:
        ensure_schema(conn)
        create_temp_table(conn)
        for file_index, path in enumerate(files, start=1):
            handle, reader = open_reader(path)
            with handle:
                for row in reader:
                    patient_id = row.get("HASTA_ID")
                    if not is_valid_patient_id(patient_id) or (args.patient_id and patient_id != args.patient_id):
                        continue
                    age = parse_age(row.get("TANI_YASI"))
                    blood_type = normalize_blood_type(row.get("Kan Grubu"))
                    if age is None and blood_type is None:
                        continue
                    observed_at = parse_time(row.get("EPISODE_TARIH")) or parse_time(row.get("TANITARIH"))
                    if observed_at is None:
                        continue
                    batch.append((patient_id, observed_at, age, blood_type))
                    scanned += 1
                    if len(batch) >= args.batch_size:
                        affected += insert_batch(conn, batch)
                        conn.commit()
                        queued += len(batch)
                        batch.clear()
            print(f"file={file_index}/{len(files)} scanned_rows={scanned} queued={queued} affected_patients={affected}", flush=True)
        if batch:
            affected += insert_batch(conn, batch)
            conn.commit()
            queued += len(batch)
    print(f"Demografi import tamamlandı. scanned_rows={scanned} queued={queued} affected_patients={affected}")


if __name__ == "__main__":
    main()
