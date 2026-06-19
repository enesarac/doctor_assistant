from __future__ import annotations

import csv
import sqlite3
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable


@dataclass(frozen=True)
class Config:
    data_dir: Path = Path("Check-Up - Data/Check_Up_Anadata")
    file_glob: str = "Anadata_*.csv"
    patient_col: str = "HASTA_ID"
    diag_col: str = "TANIKODU"
    out_csv: Path = Path("tani_kodu_sayim_hasta_bazinda.csv")
    db_path: Path = Path("tani_kodu_sayim_tmp.sqlite3")


def iter_csv_files(data_dir: Path, file_glob: str) -> list[Path]:
    return sorted(data_dir.glob(file_glob))


def open_text_file(path: Path):
    """
    Dosyalar çok büyük olabildiği için satır satır okunur.
    Encoding tarafında sorun çıkarsa 'replace' ile bozuk karakterleri atlatır.
    """
    return path.open(
        "r",
        encoding="utf-8",
        errors="replace",
        newline="",
    )


def iter_patient_diag_pairs(
    csv_path: Path,
    patient_col: str,
    diag_col: str,
) -> Iterable[tuple[str, str]]:
    with open_text_file(csv_path) as f:
        reader = csv.DictReader(f)
        if reader.fieldnames is None:
            return

        for row in reader:
            patient_id = (row.get(patient_col) or "").strip()
            diag_code = (row.get(diag_col) or "").strip()
            if not patient_id or not diag_code:
                continue
            yield patient_id, diag_code


def build_unique_pairs_db(
    *,
    csv_files: list[Path],
    patient_col: str,
    diag_col: str,
    db_path: Path,
) -> None:
    if db_path.exists():
        db_path.unlink()

    conn = sqlite3.connect(db_path)
    try:
        conn.execute("PRAGMA journal_mode=WAL;")
        conn.execute("PRAGMA synchronous=NORMAL;")
        conn.execute("PRAGMA temp_store=MEMORY;")

        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS patient_diag (
              patient_id TEXT NOT NULL,
              diag_code  TEXT NOT NULL,
              PRIMARY KEY (patient_id, diag_code)
            );
            """,
        )

        insert_sql = """
            INSERT OR IGNORE INTO patient_diag (patient_id, diag_code)
            VALUES (?, ?);
        """

        for path in csv_files:
            batch: list[tuple[str, str]] = []
            for pair in iter_patient_diag_pairs(path, patient_col, diag_col):
                batch.append(pair)
                if len(batch) >= 50_000:
                    conn.executemany(insert_sql, batch)
                    conn.commit()
                    batch.clear()

            if batch:
                conn.executemany(insert_sql, batch)
                conn.commit()

        conn.execute(
            "CREATE INDEX IF NOT EXISTS idx_diag_code ON patient_diag(diag_code);",
        )
        conn.commit()
    finally:
        conn.close()


def export_diag_counts(db_path: Path, out_csv: Path) -> None:
    conn = sqlite3.connect(db_path)
    try:
        rows = conn.execute(
            """
            SELECT
              diag_code AS TANIKODU,
              COUNT(*)  AS HASTA_SAYISI
            FROM patient_diag
            GROUP BY diag_code
            ORDER BY HASTA_SAYISI DESC;
            """,
        )

        with out_csv.open("w", encoding="utf-8", newline="") as f:
            writer = csv.writer(f)
            writer.writerow(["TANIKODU", "HASTA_SAYISI"])
            writer.writerows(rows)
    finally:
        conn.close()


def main() -> None:
    cfg = Config()
    csv_files = iter_csv_files(cfg.data_dir, cfg.file_glob)
    if not csv_files:
        raise SystemExit(
            f"CSV bulunamadı: {cfg.data_dir} içinde {cfg.file_glob}",
        )

    build_unique_pairs_db(
        csv_files=csv_files,
        patient_col=cfg.patient_col,
        diag_col=cfg.diag_col,
        db_path=cfg.db_path,
    )
    export_diag_counts(cfg.db_path, cfg.out_csv)

    print(f"Tamamlandı. Çıktı: {cfg.out_csv.resolve()}")
    print(f"Geçici DB: {cfg.db_path.resolve()}")


if __name__ == "__main__":
    main()

