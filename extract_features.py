from __future__ import annotations

import argparse
import csv
import datetime as dt
import re
import sqlite3
from dataclasses import dataclass
from typing import Iterable, Optional


@dataclass(frozen=True)
class LabAgg:
    n: int = 0
    s: float = 0.0
    s2: float = 0.0
    minv: float = 0.0
    maxv: float = 0.0
    last_time: str = ""
    last_value: float = 0.0

    def add(self, event_time: str, value: float) -> "LabAgg":
        if self.n == 0:
            return LabAgg(
                n=1,
                s=value,
                s2=value * value,
                minv=value,
                maxv=value,
                last_time=event_time,
                last_value=value,
            )
        minv = value if value < self.minv else self.minv
        maxv = value if value > self.maxv else self.maxv
        last_time = self.last_time
        last_value = self.last_value
        if event_time >= self.last_time:
            last_time = event_time
            last_value = value
        return LabAgg(
            n=self.n + 1,
            s=self.s + value,
            s2=self.s2 + value * value,
            minv=minv,
            maxv=maxv,
            last_time=last_time,
            last_value=last_value,
        )

    def mean(self) -> float:
        return self.s / self.n if self.n else 0.0

    def std(self) -> float:
        if self.n <= 1:
            return 0.0
        m = self.mean()
        var = max(0.0, (self.s2 / self.n) - (m * m))
        return var ** 0.5


def parse_dt(s: str) -> dt.datetime:
    return dt.datetime.fromisoformat(s)


def dt_to_str(d: dt.datetime) -> str:
    return d.strftime("%Y-%m-%d %H:%M:%S")


def norm_text(s: str) -> str:
    return (s or "").strip().upper()


def lab_group(code: str) -> Optional[str]:
    """
    Map raw SUB_CODE strings to a compact set of groups.
    Keep this small for the MVP.
    """
    c = norm_text(code)
    if not c:
        return None

    # CBC / anemia related
    if c in ("HEMOGLOBIN", "HEMOGLOBIN (HGB)"):
        return "HGB"
    if c == "HEMATOKRIT":
        return "HCT"
    if c == "MCV":
        return "MCV"
    if c in ("RDW-CV", "RDW CV"):
        return "RDW_CV"

    # Iron studies
    if c.startswith("FERRITIN"):
        return "FERRITIN"
    if c == "DEMIR" or c.startswith("DEMIR (FE)") or c.startswith("DEMIR,"):
        return "IRON"
    if "TRANSFERRIN" in c:
        return "TRANSFERRIN"
    if c in ("VITAMIN B12", "HOLOTRANSKOBALAMIN"):
        return "B12"

    # Thyroid
    if "TSH" in c:
        return "TSH"
    if "FT4" in c:
        return "FT4"
    if "FT3" in c:
        return "FT3"

    # Metabolic / cardio
    if c == "GLUKOZ, AÇLIK":
        return "GLU_FASTING"
    if c == "KREATININ, SERUM":
        return "CREATININE"
    if c == "EGFR":
        return "EGFR"
    if c == "TRIGLISERID":
        return "TRIGLYCERIDE"
    if c == "KOLESTEROL, TOTAL":
        return "CHOL_TOTAL"
    if c == "KOLESTEROL, HDL":
        return "CHOL_HDL"
    if c.startswith("KOLESTEROL, LDL"):
        return "CHOL_LDL"

    return None


RX_PATTERNS = {
    "rx_iron": re.compile(r"FERRO|FERRUM|TARDYFERON|DEMIR|IRON", re.IGNORECASE),
    "rx_thyroid": re.compile(r"EUTHYROX|LEVOTIRON|LEVOTIROKS|LEVOTHYROX|THYRO", re.IGNORECASE),
    "rx_antihypertensive": re.compile(
        r"AMLODIP|NORVASC|DELIX|RAMIPRIL|LOSARTAN|VALSARTAN|DIOVAN|TENSINOR|CONCOR|BELOC|"
        r"NIFEDIPIN|ADALAT|ALDACTONE|SPIRONOLACTON|FUROSEMID|LASIX|ATACAND|CANDESARTAN|"
        r"TELMISARTAN|MICARDIS|IRBESARTAN|APROVEL|OLMESARTAN|BISOPROLOL|METOPROLOL",
        re.IGNORECASE,
    ),
    "rx_statin": re.compile(r"ATORVASTATIN|ROSUVASTATIN|SIMVASTATIN|PRAVASTATIN|FLUVASTATIN|LIPITOR|CRESTOR|ZOCOR", re.IGNORECASE),
    "rx_antidiabetic": re.compile(
        r"METFORMIN|GLIFOR|GLUCOPHAGE|INSULIN|LANTUS|HUMALOG|NOVORAPID|DIAMICRON|GLICLAZIDE|"
        r"SITAGLIPTIN|JANUVIA|EMPAGLIFLOZIN|JARDIANCE|DAPAGLIFLOZIN|FORZIGA|VICTOZA|OZEMPIC",
        re.IGNORECASE,
    ),
    "rx_b12_folate": re.compile(r"\bB12\b|FOLIK|FOLIC|FOLAT|DODEX|BENEXOL", re.IGNORECASE),
    "rx_diuretic": re.compile(r"FUROSEMID|LASIX|HIDROKLOROTIAZID|HYDROCHLOROTHIAZIDE|INDAPAMID|ALDACTONE|SPIRONOLACTON", re.IGNORECASE),
    "rx_antiplatelet": re.compile(r"ASPIRIN|CORASP[Iİ]N|ECOPIRIN|PLAVIX|CLOPIDOGREL|KLOPIDOGREL|BRILINTA|TICAGRELOR", re.IGNORECASE),
}


COMORBIDITY_RANGES = {
    "diabetes": [("E", 10, 14)],
    "thyroid": [("E", 0, 7)],
    "anemia": [("D", 50, 64)],
    "ckd": [("N", 18, 19)],
    "heart_failure": [("I", 50, 50)],
    "ischemic_heart": [("I", 20, 25)],
    "stroke": [("I", 60, 69)],
    "lipid": [("E", 78, 78)],
    "obesity": [("E", 66, 66)],
    "copd": [("J", 40, 47)],
    "malignancy": [("C", 0, 97)],
    "liver": [("K", 70, 77)],
    "depression": [("F", 32, 33)],
}


def icd_letter_num(code: str) -> Optional[tuple[str, int]]:
    s = norm_text(code).replace(".", "")
    m = re.match(r"^([A-Z])(\d{2})", s)
    if not m:
        return None
    return m.group(1), int(m.group(2))


def comorbidity_groups(code: str) -> list[str]:
    parsed = icd_letter_num(code)
    if parsed is None:
        return []
    letter, num = parsed
    out = []
    for group, ranges in COMORBIDITY_RANGES.items():
        if any(letter == r_letter and start <= num <= end for r_letter, start, end in ranges):
            out.append(group)
    return out


LAB_THRESHOLD_FLAGS = [
    ("HGB_low_lt12", "HGB", lambda value, unit: value < 12.0),
    ("HGB_low_lt13", "HGB", lambda value, unit: value < 13.0),
    ("MCV_low_lt80", "MCV", lambda value, unit: value < 80.0),
    ("RDW_high_gt14_5", "RDW_CV", lambda value, unit: value > 14.5),
    ("FERRITIN_low_lt30", "FERRITIN", lambda value, unit: value < 30.0),
    ("IRON_low_lt60", "IRON", lambda value, unit: value < 60.0),
    ("TSH_low_lt0_4", "TSH", lambda value, unit: value < 0.4),
    ("TSH_high_gt4", "TSH", lambda value, unit: value > 4.0),
    ("TSH_high_gt10", "TSH", lambda value, unit: value > 10.0),
    ("FT4_low", "FT4", lambda value, unit: ft4_low(value, unit)),
    ("FT4_high", "FT4", lambda value, unit: ft4_high(value, unit)),
    ("EGFR_low_lt60", "EGFR", lambda value, unit: value < 60.0),
    ("LDL_high_ge130", "CHOL_LDL", lambda value, unit: value >= 130.0),
    ("TG_high_ge150", "TRIGLYCERIDE", lambda value, unit: value >= 150.0),
    ("CHOL_high_ge200", "CHOL_TOTAL", lambda value, unit: value >= 200.0),
    ("GLU_FASTING_high_ge100", "GLU_FASTING", lambda value, unit: value >= 100.0),
    ("GLU_FASTING_diabetes_ge126", "GLU_FASTING", lambda value, unit: value >= 126.0),
]


def ft4_low(value: float, unit: str) -> Optional[bool]:
    u = norm_text(unit)
    if "PMOL" in u:
        return value < 12.0
    if "NG/DL" in u:
        return value < 0.8
    return None


def ft4_high(value: float, unit: str) -> Optional[bool]:
    u = norm_text(unit)
    if "PMOL" in u:
        return value > 22.0
    if "NG/DL" in u:
        return value > 1.8
    return None


def days_between(later: dt.datetime, earlier: dt.datetime) -> float:
    return max(0.0, (later - earlier).total_seconds() / 86400.0)


def main() -> None:
    ap = argparse.ArgumentParser(description="Extract simple tabular features from events DB using (patient_id,t0) rows.")
    ap.add_argument("--db", default="events_ex.sqlite3")
    ap.add_argument(
        "--dx-db",
        default=None,
        help="Optional SQLite DB with table dx_visit(patient_id,event_time,diag_code). If set, DX features use this DB (visit-aligned).",
    )
    ap.add_argument("--dataset", default="dataset_ex_r2.csv")
    ap.add_argument("--out", default="features_ex_r2_365d.csv")
    ap.add_argument("--history-days", type=int, default=365)
    args = ap.parse_args()

    con = sqlite3.connect(args.db)
    dx_con = sqlite3.connect(args.dx_db) if args.dx_db else None
    try:
        cur = con.cursor()
        dx_cur = dx_con.cursor() if dx_con else None

        with open(args.dataset, "r", encoding="utf-8", newline="") as f:
            rows = list(csv.DictReader(f))

        # First pass: build features per row
        out_rows: list[dict[str, str]] = []

        base_windows = [30, 90, 180, 365]
        windows = sorted({w for w in base_windows if w <= args.history_days} | {args.history_days})

        for row in rows:
            patient_id = row["patient_id"]
            t0 = row["t0"]
            t0_dt = parse_dt(t0)
            start = dt_to_str(t0_dt - dt.timedelta(days=args.history_days))

            features: dict[str, str] = {"patient_id": patient_id, "t0": t0}

            window_starts = {w: dt_to_str(t0_dt - dt.timedelta(days=w)) for w in windows}

            # DX aggregates (use dx_visit DB if provided; otherwise use events DB)
            if dx_cur is not None:
                dx_rows = dx_cur.execute(
                    """
                    select event_time, diag_code
                    from dx_visit
                    where patient_id=?
                      and event_time>=?
                      and event_time<=?
                    order by event_time
                    """,
                    (patient_id, start, t0),
                ).fetchall()
                for w in windows:
                    w_start = window_starts[w]
                    count_w = 0
                    uniq_w: set[str] = set()
                    comorb_any = {group: 0 for group in COMORBIDITY_RANGES}
                    for event_time, diag_code in dx_rows:
                        if event_time >= w_start:
                            count_w += 1
                            if diag_code:
                                uniq_w.add(diag_code)
                                for group in comorbidity_groups(diag_code):
                                    comorb_any[group] = 1
                    features[f"dx_count_{w}d"] = str(count_w)
                    features[f"dx_unique_{w}d"] = str(len(uniq_w))
                    for group, any_value in comorb_any.items():
                        features[f"comorb_{group}_any_{w}d"] = str(any_value)
            else:
                dx_rows = cur.execute(
                    """
                    select event_time, code
                    from events
                    where patient_id=?
                      and event_type='DX'
                      and event_time>=?
                      and event_time<=?
                    order by event_time
                    """,
                    (patient_id, start, t0),
                ).fetchall()
                for w in windows:
                    w_start = window_starts[w]
                    count_w = 0
                    uniq_w: set[str] = set()
                    comorb_any = {group: 0 for group in COMORBIDITY_RANGES}
                    for event_time, code in dx_rows:
                        if event_time >= w_start:
                            count_w += 1
                            if code:
                                uniq_w.add(code)
                                for group in comorbidity_groups(code):
                                    comorb_any[group] = 1
                    features[f"dx_count_{w}d"] = str(count_w)
                    features[f"dx_unique_{w}d"] = str(len(uniq_w))
                    for group, any_value in comorb_any.items():
                        features[f"comorb_{group}_any_{w}d"] = str(any_value)

            comorb_counts_365 = {group: 0 for group in COMORBIDITY_RANGES}
            for _event_time, code in dx_rows:
                if _event_time < window_starts[args.history_days]:
                    continue
                for group in comorbidity_groups(code):
                    comorb_counts_365[group] += 1
            total_groups_365 = 0
            for group, count in comorb_counts_365.items():
                features[f"comorb_{group}_count_{args.history_days}d"] = str(count)
                if count > 0:
                    total_groups_365 += 1
            features[f"comorb_total_groups_{args.history_days}d"] = str(total_groups_365)

            # RX aggregates (pattern counts)
            rx_rows = cur.execute(
                """
                select event_time, code
                from events
                where patient_id=?
                  and event_type='RX'
                  and event_time>=?
                  and event_time<=?
                order by event_time
                """,
                (patient_id, start, t0),
            ).fetchall()
            for key in RX_PATTERNS:
                for w in windows:
                    features[f"{key}_count_{w}d"] = "0"
                    features[f"{key}_any_{w}d"] = "0"
                features[f"{key}_active_months_{args.history_days}d"] = "0"
                features[f"{key}_days_since_last_{args.history_days}d"] = ""
            rx_months = {key: set() for key in RX_PATTERNS}
            rx_last_time = {key: "" for key in RX_PATTERNS}
            for event_time, name in rx_rows:
                for w in windows:
                    if event_time < window_starts[w]:
                        continue
                    for key, rx in RX_PATTERNS.items():
                        if rx.search(name or ""):
                            c = int(features[f"{key}_count_{w}d"])
                            features[f"{key}_count_{w}d"] = str(c + 1)
                            features[f"{key}_any_{w}d"] = "1"
                            if w == args.history_days:
                                rx_months[key].add(event_time[:7])
                                if event_time >= rx_last_time[key]:
                                    rx_last_time[key] = event_time
            for key in RX_PATTERNS:
                features[f"{key}_active_months_{args.history_days}d"] = str(len(rx_months[key]))
                if rx_last_time[key]:
                    features[f"{key}_days_since_last_{args.history_days}d"] = f"{days_between(t0_dt, parse_dt(rx_last_time[key])):.6g}"

            # LAB aggregates for selected groups
            lab_rows = cur.execute(
                """
                select event_time, code, value_num, unit
                from events
                where patient_id=?
                  and event_type='LAB'
                  and event_time>=?
                  and event_time<=?
                  and value_num is not null
                order by event_time
                """,
                (patient_id, start, t0),
            ).fetchall()

            group_values: dict[str, list[tuple[str, float, str]]] = {}
            for event_time, code, value_num, unit in lab_rows:
                group = lab_group(code)
                if group is None:
                    continue
                group_values.setdefault(group, []).append((event_time, float(value_num), unit or ""))

            # Emit fixed columns for known groups (missing -> empty)
            groups = [
                "HGB",
                "HCT",
                "MCV",
                "RDW_CV",
                "FERRITIN",
                "IRON",
                "TRANSFERRIN",
                "B12",
                "TSH",
                "FT4",
                "FT3",
                "GLU_FASTING",
                "CREATININE",
                "EGFR",
                "TRIGLYCERIDE",
                "CHOL_TOTAL",
                "CHOL_HDL",
                "CHOL_LDL",
            ]
            for g in groups:
                values = group_values.get(g, [])
                for w in windows:
                    w_start = window_starts[w]
                    agg = LabAgg()
                    for event_time, value_num, _unit in values:
                        if event_time >= w_start:
                            agg = agg.add(event_time, float(value_num))
                    if agg.n == 0:
                        features[f"lab_{g}_n_{w}d"] = "0"
                        features[f"lab_{g}_last_{w}d"] = ""
                        features[f"lab_{g}_mean_{w}d"] = ""
                        features[f"lab_{g}_min_{w}d"] = ""
                        features[f"lab_{g}_max_{w}d"] = ""
                        features[f"lab_{g}_std_{w}d"] = ""
                    else:
                        features[f"lab_{g}_n_{w}d"] = str(agg.n)
                        features[f"lab_{g}_last_{w}d"] = f"{agg.last_value:.6g}"
                        features[f"lab_{g}_mean_{w}d"] = f"{agg.mean():.6g}"
                        features[f"lab_{g}_min_{w}d"] = f"{agg.minv:.6g}"
                        features[f"lab_{g}_max_{w}d"] = f"{agg.maxv:.6g}"
                        features[f"lab_{g}_std_{w}d"] = f"{agg.std():.6g}"

                values_365 = [v for v in values if v[0] >= window_starts[args.history_days]]
                if values_365:
                    first_time, first_value, _first_unit = values_365[0]
                    last_time, last_value, _last_unit = values_365[-1]
                    features[f"lab_{g}_days_since_last_{args.history_days}d"] = f"{days_between(t0_dt, parse_dt(last_time)):.6g}"
                    if len(values_365) >= 2:
                        prev_time, prev_value, _prev_unit = values_365[-2]
                        features[f"lab_{g}_delta_last_prev_{args.history_days}d"] = f"{last_value - prev_value:.6g}"
                        span_days = days_between(parse_dt(last_time), parse_dt(first_time))
                        features[f"lab_{g}_slope_per_day_{args.history_days}d"] = f"{((last_value - first_value) / span_days):.6g}" if span_days > 0 else ""
                    else:
                        features[f"lab_{g}_delta_last_prev_{args.history_days}d"] = ""
                        features[f"lab_{g}_slope_per_day_{args.history_days}d"] = ""
                else:
                    features[f"lab_{g}_days_since_last_{args.history_days}d"] = ""
                    features[f"lab_{g}_delta_last_prev_{args.history_days}d"] = ""
                    features[f"lab_{g}_slope_per_day_{args.history_days}d"] = ""

            for flag_name, group, predicate in LAB_THRESHOLD_FLAGS:
                values_365 = [v for v in group_values.get(group, []) if v[0] >= window_starts[args.history_days]]
                any_flag = None
                last_flag = None
                for _event_time, value_num, unit in values_365:
                    flag = predicate(value_num, unit)
                    if flag is None:
                        continue
                    any_flag = bool(flag) if any_flag is None else (any_flag or bool(flag))
                    last_flag = bool(flag)
                features[f"lab_{flag_name}_any_{args.history_days}d"] = "" if any_flag is None else str(int(any_flag))
                features[f"lab_{flag_name}_last_{args.history_days}d"] = "" if last_flag is None else str(int(last_flag))

            out_rows.append(features)

        # Write
        fieldnames = sorted({k for r in out_rows for k in r.keys()})
        with open(args.out, "w", encoding="utf-8", newline="") as f:
            w = csv.DictWriter(f, fieldnames=fieldnames)
            w.writeheader()
            w.writerows(out_rows)

        print("db:", args.db)
        print("dataset:", args.dataset)
        print("out:", args.out)
        print("rows:", len(out_rows))
        print("cols:", len(fieldnames))
    finally:
        if dx_con is not None:
            dx_con.close()
        con.close()


if __name__ == "__main__":
    main()
