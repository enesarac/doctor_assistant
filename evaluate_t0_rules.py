from __future__ import annotations

import argparse
import datetime as dt
import sqlite3
from dataclasses import dataclass
from typing import Iterable, Optional


@dataclass(frozen=True)
class Rule:
    name: str
    cutoff: str
    min_before: int
    min_after_in_label: int


def iter_patients(cur: sqlite3.Cursor) -> Iterable[str]:
    # Important: materialize list first because we run nested queries on the same cursor.
    rows = cur.execute("select distinct patient_id from events").fetchall()
    for (patient_id,) in rows:
        yield patient_id


def min_event_time_after(cur: sqlite3.Cursor, patient_id: str, cutoff: str) -> Optional[str]:
    return cur.execute(
        "select min(event_time) from events where patient_id=? and event_time>=?",
        (patient_id, cutoff),
    ).fetchone()[0]


def count_before(cur: sqlite3.Cursor, patient_id: str, t0: str) -> int:
    return cur.execute(
        "select count(*) from events where patient_id=? and event_time<?",
        (patient_id, t0),
    ).fetchone()[0]


def count_between(cur: sqlite3.Cursor, patient_id: str, start: str, end: str) -> int:
    return cur.execute(
        "select count(*) from events where patient_id=? and event_time>=? and event_time<=?",
        (patient_id, start, end),
    ).fetchone()[0]


def has_dx(cur: sqlite3.Cursor, patient_id: str, code: str, start: str, end: str) -> bool:
    return (
        cur.execute(
            """
            select 1
            from events
            where patient_id=?
              and event_type='DX'
              and code=?
              and event_time>=?
              and event_time<=?
            limit 1
            """,
            (patient_id, code, start, end),
        ).fetchone()
        is not None
    )


def incident_label(cur: sqlite3.Cursor, patient_id: str, code: str, t0: str, end: str) -> Optional[int]:
    # If pre-existing, return None (exclude from incident cohort)
    pre = (
        cur.execute(
            "select 1 from events where patient_id=? and event_type='DX' and code=? and event_time<? limit 1",
            (patient_id, code, t0),
        ).fetchone()
        is not None
    )
    if pre:
        return None
    return 1 if has_dx(cur, patient_id, code, t0, end) else 0


def bucket(n: int) -> str:
    if n == 0:
        return "0"
    if n <= 5:
        return "1-5"
    if n <= 20:
        return "6-20"
    if n <= 100:
        return "21-100"
    if n <= 500:
        return "101-500"
    if n <= 2000:
        return "501-2000"
    return "2001+"


def main() -> None:
    ap = argparse.ArgumentParser(description="Compare candidate t0 rules on events DB.")
    ap.add_argument("--db", default="events_ex.sqlite3")
    ap.add_argument("--label-days", type=int, default=365)
    args = ap.parse_args()

    rules = [
        Rule(name="R1_cut2018_minBefore0_minAfter0", cutoff="2018-01-01 00:00:00", min_before=0, min_after_in_label=0),
        Rule(
            name="R2_cut2018_minBefore50_minAfter10",
            cutoff="2018-01-01 00:00:00",
            min_before=50,
            min_after_in_label=10,
        ),
        Rule(
            name="R3_cut2019_minBefore100_minAfter20",
            cutoff="2019-01-01 00:00:00",
            min_before=100,
            min_after_in_label=20,
        ),
    ]

    con = sqlite3.connect(args.db)
    try:
        cur = con.cursor()
        total_patients = cur.execute("select count(distinct patient_id) from events").fetchone()[0]
        print("db:", args.db)
        print("patients_total:", total_patients)
        print("label_days:", args.label_days)

        for rule in rules:
            kept = 0
            no_t0 = 0
            fail_before = 0
            fail_after = 0
            before_buckets: dict[str, int] = {}
            after_buckets: dict[str, int] = {}
            labels = {"I10": {"kept": 0, "pos": 0}, "D50": {"kept": 0, "pos": 0}, "E03": {"kept": 0, "pos": 0}}

            for patient_id in iter_patients(cur):
                t0 = min_event_time_after(cur, patient_id, rule.cutoff)
                if t0 is None:
                    no_t0 += 1
                    continue

                b = count_before(cur, patient_id, t0)
                if b < rule.min_before:
                    fail_before += 1
                    continue

                t0_dt = dt.datetime.fromisoformat(t0)
                end = (t0_dt + dt.timedelta(days=args.label_days)).strftime("%Y-%m-%d %H:%M:%S")
                after_in_label = count_between(cur, patient_id, t0, end)
                if after_in_label < rule.min_after_in_label:
                    fail_after += 1
                    continue

                kept += 1
                before_buckets[bucket(b)] = before_buckets.get(bucket(b), 0) + 1
                after_buckets[bucket(after_in_label)] = after_buckets.get(bucket(after_in_label), 0) + 1

                for code in ("I10", "D50", "E03"):
                    lab = incident_label(cur, patient_id, code, t0, end)
                    if lab is None:
                        continue
                    labels[code]["kept"] += 1
                    labels[code]["pos"] += int(lab == 1)

            print("\n===", rule.name, "===")
            print("cutoff:", rule.cutoff, "min_before:", rule.min_before, "min_after_in_label:", rule.min_after_in_label)
            print("kept_patients:", kept)
            print("dropped_no_t0:", no_t0, "dropped_before:", fail_before, "dropped_after:", fail_after)

            def fmt_buckets(d: dict[str, int]) -> str:
                order = ["0", "1-5", "6-20", "21-100", "101-500", "501-2000", "2001+"]
                return ", ".join([f"{k}:{d.get(k,0)}" for k in order if d.get(k, 0) > 0]) or "(none)"

            print("before_events_buckets:", fmt_buckets(before_buckets))
            print("after_in_label_buckets:", fmt_buckets(after_buckets))
            for code in ("I10", "D50", "E03"):
                denom = labels[code]["kept"]
                pos = labels[code]["pos"]
                rate = (pos / denom) if denom else 0.0
                print(f"incident_label[{code}] kept={denom} pos={pos} pos_rate={rate:.2%}")
    finally:
        con.close()


if __name__ == "__main__":
    main()
