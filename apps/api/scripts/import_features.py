from __future__ import annotations

import argparse
import csv
import os
from datetime import datetime
from pathlib import Path

import psycopg
from psycopg.types.json import Jsonb


LABEL_COLUMNS = {"label_I10", "label_D50", "label_E03"}
META_COLUMNS = {"patient_id", "t0", "events_before_t0", "events_in_label_window"} | LABEL_COLUMNS


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Import precomputed clinical features into PostgreSQL.")
    parser.add_argument("--train-csv", default="train_full_r2_visit_dx_mt0_clinical_365d.csv")
    parser.add_argument("--database-url", default=os.getenv("DATABASE_URL"))
    parser.add_argument("--limit", type=int, default=None)
    return parser.parse_args()


def parse_t0(value: str) -> datetime:
    return datetime.fromisoformat(value.replace("Z", "+00:00"))


def main() -> None:
    args = parse_args()
    if not args.database_url:
        raise SystemExit("DATABASE_URL gerekli.")

    path = Path(args.train_csv)
    if not path.exists():
        raise SystemExit(f"CSV bulunamadı: {path}")

    with psycopg.connect(args.database_url) as conn, path.open("r", encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle)
        with conn.cursor() as cur:
            for index, row in enumerate(reader, start=1):
                if args.limit and index > args.limit:
                    break
                patient_id = row["patient_id"]
                t0 = parse_t0(row["t0"])
                feature_json = {
                    key: float(value) if value not in ("", "nan", "NaN") else None
                    for key, value in row.items()
                    if key not in META_COLUMNS
                }
                cur.execute(
                    """
                    insert into patients(patient_id, first_seen_at, last_seen_at, display_label)
                    values (%s, %s, %s, %s)
                    on conflict (patient_id) do update set last_seen_at = excluded.last_seen_at
                    """,
                    (patient_id, t0, t0, None),
                )
                cur.execute(
                    """
                    insert into patient_features(patient_id, t0, features_json, feature_version, is_stale)
                    values (%s, %s, %s, %s, false)
                    on conflict (patient_id, t0)
                    do update set features_json = excluded.features_json, updated_at = now(), is_stale = false
                    """,
                    (patient_id, t0, Jsonb(feature_json), "clinical_365d_v1"),
                )
            conn.commit()
    print(f"Import tamamlandı: {min(index, args.limit or index)} satır")


if __name__ == "__main__":
    main()
