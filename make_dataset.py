from __future__ import annotations

import argparse
import datetime as dt
import sqlite3
from typing import Optional, Sequence


def has_dx(cur: sqlite3.Cursor, patient_id: str, code: str, start: str, end: str) -> bool:
    return (
        cur.execute(
            """
            select 1
            from events
            where patient_id=?
              and event_type='DX'
              and code=?
              and event_time>?
              and event_time<=?
            limit 1
            """,
            (patient_id, code, start, end),
        ).fetchone()
        is not None
    )


def pre_existing_dx(cur: sqlite3.Cursor, patient_id: str, code: str, t0: str) -> bool:
    return (
        cur.execute(
            """
            select 1
            from events
            where patient_id=?
              and event_type='DX'
              and code=?
              and event_time<?
            limit 1
            """,
            (patient_id, code, t0),
        ).fetchone()
        is not None
    ) 


def _dt(s: str) -> dt.datetime:
    return dt.datetime.fromisoformat(s)


def _dt_str(d: dt.datetime) -> str:
    return d.strftime("%Y-%m-%d %H:%M:%S")


def _count_events_before(cur: sqlite3.Cursor, patient_id: str, t0: str) -> int:
    return cur.execute(
        "select count(*) from events where patient_id=? and event_time<?",
        (patient_id, t0),
    ).fetchone()[0]


def _count_events_in_window(cur: sqlite3.Cursor, patient_id: str, start: str, end: str) -> int:
    return cur.execute(
        "select count(*) from events where patient_id=? and event_time>=? and event_time<=?",
        (patient_id, start, end),
    ).fetchone()[0]


def _dx_pre_existing(dx_cur: sqlite3.Cursor, patient_id: str, code: str, t0: str) -> bool:
    return (
        dx_cur.execute(
            "select 1 from dx_visit where patient_id=? and diag_code=? and event_time<? limit 1",
            (patient_id, code, t0),
        ).fetchone()
        is not None
    )


def _dx_in_window(dx_cur: sqlite3.Cursor, patient_id: str, code: str, start: str, end: str) -> bool:
    return (
        dx_cur.execute(
            "select 1 from dx_visit where patient_id=? and diag_code=? and event_time>? and event_time<=? limit 1",
            (patient_id, code, start, end),
        ).fetchone()
        is not None
    )


def _iter_visit_times(
    visits_cur: sqlite3.Cursor,
    patient_id: str,
    cutoff: str,
) -> Sequence[str]:
    return [
        r[0]
        for r in visits_cur.execute(
            "select visit_time from visits where patient_id=? and visit_time>=? order by visit_time",
            (patient_id, cutoff),
        ).fetchall()
    ]


def main() -> None:
    ap = argparse.ArgumentParser(description="Create a simple (patient_id,t0,labels) dataset from events DB.")
    ap.add_argument("--db", default="events_ex.sqlite3")
    ap.add_argument("--out", default="dataset_ex_r2.csv")
    ap.add_argument("--cutoff", default="2018-01-01 00:00:00")
    ap.add_argument(
        "--t0-source",
        choices=["all", "dx", "visits_db"],
        default="all",
        help="How to choose t0 after cutoff: from all events, only DX events, or an external visits DB.",
    )
    ap.add_argument(
        "--visits-db",
        default=None,
        help="When --t0-source=visits_db, path to a SQLite DB with table visits(patient_id, visit_time).",
    )
    ap.add_argument(
        "--dx-db",
        default=None,
        help="Optional: SQLite DB to use for DX pre/post checks. Must contain dx_visit(patient_id,event_time,diag_code).",
    )
    ap.add_argument("--max-t0-per-patient", type=int, default=1)
    ap.add_argument("--min-gap-days", type=int, default=0)
    ap.add_argument(
        "--label-mode",
        choices=["strict_3", "per_label"],
        default="strict_3",
        help="strict_3: drop row if ANY label is pre-existing; per_label: leave that label blank and keep row.",
    )
    ap.add_argument("--label-days", type=int, default=365)
    ap.add_argument("--min-before-events", type=int, default=50)
    ap.add_argument("--min-after-events-in-label", type=int, default=10)
    args = ap.parse_args()

    con = sqlite3.connect(args.db)
    try:
        cur = con.cursor()
        patient_ids = [r[0] for r in cur.execute("select distinct patient_id from events").fetchall()]
        visits_con = None
        visits_cur = None
        dx_con = None
        dx_cur = None
        if args.t0_source == "visits_db":
            if not args.visits_db:
                raise SystemExit("--visits-db is required when --t0-source=visits_db")
            visits_con = sqlite3.connect(args.visits_db)
            visits_cur = visits_con.cursor()
        if args.dx_db:
            dx_con = sqlite3.connect(args.dx_db)
            dx_cur = dx_con.cursor()

        out_path = args.out
        with open(out_path, "w", encoding="utf-8", newline="") as f:
            f.write(
                "patient_id,t0,events_before_t0,events_in_label_window,"
                "label_I10,label_D50,label_E03\n",
            )

            kept = 0
            dropped_no_t0 = 0
            dropped_before = 0
            dropped_after = 0
            dropped_gap = 0

            for patient_id in patient_ids:
                if args.t0_source == "visits_db":
                    visit_times = _iter_visit_times(visits_cur, patient_id, args.cutoff)
                else:
                    # Legacy single-t0 mode: synthesize candidates by taking just the earliest t0.
                    if args.t0_source == "dx":
                        t0 = cur.execute(
                            "select min(event_time) from events where patient_id=? and event_type='DX' and event_time>=?",
                            (patient_id, args.cutoff),
                        ).fetchone()[0]
                    else:
                        t0 = cur.execute(
                            "select min(event_time) from events where patient_id=? and event_time>=?",
                            (patient_id, args.cutoff),
                        ).fetchone()[0]
                    visit_times = [t0] if t0 is not None else []

                if not visit_times:
                    dropped_no_t0 += 1
                    continue

                selected: list[str] = []
                last_selected_dt: Optional[dt.datetime] = None
                for t0 in visit_times:
                    if t0 is None:
                        continue

                    t0_dt = _dt(t0)
                    if last_selected_dt is not None and args.min_gap_days > 0:
                        if (t0_dt - last_selected_dt).days < args.min_gap_days:
                            dropped_gap += 1
                            continue

                    events_before = _count_events_before(cur, patient_id, t0)
                    if events_before < args.min_before_events:
                        dropped_before += 1
                        continue

                    end = _dt_str(t0_dt + dt.timedelta(days=args.label_days))
                    events_in_label = _count_events_in_window(cur, patient_id, t0, end)
                    if events_in_label < args.min_after_events_in_label:
                        dropped_after += 1
                        continue

                    # Per-label incident / strict mode
                    if dx_cur is None:
                        pre_i10 = pre_existing_dx(cur, patient_id, "I10", t0)
                        pre_d50 = pre_existing_dx(cur, patient_id, "D50", t0)
                        pre_e03 = pre_existing_dx(cur, patient_id, "E03", t0)
                        post_i10 = has_dx(cur, patient_id, "I10", t0, end)
                        post_d50 = has_dx(cur, patient_id, "D50", t0, end)
                        post_e03 = has_dx(cur, patient_id, "E03", t0, end)
                    else:
                        pre_i10 = _dx_pre_existing(dx_cur, patient_id, "I10", t0)
                        pre_d50 = _dx_pre_existing(dx_cur, patient_id, "D50", t0)
                        pre_e03 = _dx_pre_existing(dx_cur, patient_id, "E03", t0)
                        post_i10 = _dx_in_window(dx_cur, patient_id, "I10", t0, end)
                        post_d50 = _dx_in_window(dx_cur, patient_id, "D50", t0, end)
                        post_e03 = _dx_in_window(dx_cur, patient_id, "E03", t0, end)

                    if args.label_mode == "strict_3":
                        if pre_i10 or pre_d50 or pre_e03:
                            continue
                        li10 = 1 if post_i10 else 0
                        ld50 = 1 if post_d50 else 0
                        le03 = 1 if post_e03 else 0
                    else:
                        li10 = "" if pre_i10 else ("1" if post_i10 else "0")
                        ld50 = "" if pre_d50 else ("1" if post_d50 else "0")
                        le03 = "" if pre_e03 else ("1" if post_e03 else "0")

                    f.write(f"{patient_id},{t0},{events_before},{events_in_label},{li10},{ld50},{le03}\n")
                    kept += 1
                    selected.append(t0)
                    last_selected_dt = t0_dt
                    if len(selected) >= args.max_t0_per_patient:
                        break

        print("db:", args.db)
        print("out:", out_path)
        print("t0_source:", args.t0_source)
        if args.t0_source == "visits_db":
            print("visits_db:", args.visits_db)
        if args.dx_db:
            print("dx_db:", args.dx_db)
        print("label_mode:", args.label_mode)
        print("max_t0_per_patient:", args.max_t0_per_patient, "min_gap_days:", args.min_gap_days)
        print(
            "rule: cutoff",
            args.cutoff,
            "min_before",
            args.min_before_events,
            "min_after_in_label",
            args.min_after_events_in_label,
        )
        print("kept_rows:", kept)
        print("dropped_no_t0:", dropped_no_t0, "dropped_before:", dropped_before, "dropped_after:", dropped_after)
        print("dropped_gap:", dropped_gap)
    finally:
        if visits_con is not None:
            visits_con.close()
        if dx_con is not None:
            dx_con.close()
        con.close()


if __name__ == "__main__":
    main()
