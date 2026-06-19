from __future__ import annotations

import argparse
import datetime as dt
import sqlite3


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--db", default="events_ex.sqlite3")
    ap.add_argument("--patient-id", default=None)
    ap.add_argument("--t0-cutoff", default="2018-01-01 00:00:00")
    ap.add_argument("--label-days", type=int, default=365)
    args = ap.parse_args()

    con = sqlite3.connect(args.db)
    try:
        cur = con.cursor()
        if args.patient_id:
            patient_id = args.patient_id
        else:
            patient_id = cur.execute(
                "select patient_id from events group by patient_id order by count(*) desc limit 1",
            ).fetchone()[0]

        t0 = cur.execute(
            "select min(event_time) from events where patient_id=? and event_time>=?",
            (patient_id, args.t0_cutoff),
        ).fetchone()[0]
        if t0 is None:
            raise SystemExit(f"t0 bulunamadı: patient_id={patient_id} cutoff={args.t0_cutoff}")

        t0_dt = dt.datetime.fromisoformat(t0)
        end = (t0_dt + dt.timedelta(days=args.label_days)).strftime("%Y-%m-%d %H:%M:%S")
        start = (t0_dt - dt.timedelta(days=30)).strftime("%Y-%m-%d %H:%M:%S")

        before = cur.execute(
            "select count(*) from events where patient_id=? and event_time<?",
            (patient_id, t0),
        ).fetchone()[0]
        after = cur.execute(
            "select count(*) from events where patient_id=? and event_time>=?",
            (patient_id, t0),
        ).fetchone()[0]

        print("chosen_patient:", patient_id)
        print("t0:", t0)
        print("events_before_t0:", before)
        print("events_after_t0:", after)
        print("label_window_end:", end)

        for code in ("I10", "D50", "E03"):
            pre_existing = (
                cur.execute(
                    "select 1 from events where patient_id=? and event_type='DX' and code=? and event_time<? limit 1",
                    (patient_id, code, t0),
                ).fetchone()
                is not None
            )
            post = (
                cur.execute(
                    "select 1 from events where patient_id=? and event_type='DX' and code=? and event_time>? and event_time<=? limit 1",
                    (patient_id, code, t0, end),
                ).fetchone()
                is not None
            )
            label = False if pre_existing else post
            print(f"label[{code}] incident:", label, " (pre_existing:", pre_existing, "post_in_window:", post, ")")

        print("\n--- timeline around t0 (±30 days), first 40 rows ---")
        rows = cur.execute(
            """
            select event_time,event_type,code,value_num,unit
            from events
            where patient_id=? and event_time>=? and event_time<=?
            order by event_time
            limit 40
            """,
            (patient_id, start, end),
        ).fetchall()
        for event_time, event_type, code, value_num, unit in rows:
            if event_type == "LAB":
                v = "" if value_num is None else value_num
                u = "" if unit is None else unit
                print(event_time, event_type, code, v, u)
            else:
                print(event_time, event_type, code)
    finally:
        con.close()


if __name__ == "__main__":
    main()

