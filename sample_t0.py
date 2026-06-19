from __future__ import annotations

import argparse
import datetime as dt
import random
import sqlite3


def label_incident(cur: sqlite3.Cursor, patient_id: str, code: str, t0: str, end: str) -> int:
    pre = (
        cur.execute(
            "select 1 from events where patient_id=? and event_type='DX' and code=? and event_time<? limit 1",
            (patient_id, code, t0),
        ).fetchone()
        is not None
    )
    if pre:
        return 0
    post = (
        cur.execute(
            "select 1 from events where patient_id=? and event_type='DX' and code=? and event_time>? and event_time<=? limit 1",
            (patient_id, code, t0, end),
        ).fetchone()
        is not None
    )
    return 1 if post else 0


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--db", default="events_ex.sqlite3")
    ap.add_argument("--cutoff", default="2018-01-01 00:00:00")
    ap.add_argument("--label-days", type=int, default=365)
    ap.add_argument("--min-events-after-cutoff", type=int, default=200)
    ap.add_argument("--n", type=int, default=10)
    ap.add_argument("--seed", type=int, default=42)
    args = ap.parse_args()

    con = sqlite3.connect(args.db)
    try:
        cur = con.cursor()
        candidates = [
            r[0]
            for r in cur.execute(
                """
                select patient_id
                from events
                where event_time>=?
                group by patient_id
                having count(*)>=?
                limit 50000
                """,
                (args.cutoff, args.min_events_after_cutoff),
            ).fetchall()
        ]
        random.seed(args.seed)
        sample = random.sample(candidates, min(args.n, len(candidates)))

        print("cutoff", args.cutoff, "candidates", len(candidates), "sample", len(sample))
        print("patient_id\tt0\tbefore\tafter\tlabel_I10\tlabel_D50\tlabel_E03")
        for patient_id in sample:
            t0 = cur.execute(
                "select min(event_time) from events where patient_id=? and event_time>=?",
                (patient_id, args.cutoff),
            ).fetchone()[0]
            if not t0:
                continue
            before = cur.execute(
                "select count(*) from events where patient_id=? and event_time<?",
                (patient_id, t0),
            ).fetchone()[0]
            after = cur.execute(
                "select count(*) from events where patient_id=? and event_time>=?",
                (patient_id, t0),
            ).fetchone()[0]

            t0_dt = dt.datetime.fromisoformat(t0)
            end = (t0_dt + dt.timedelta(days=args.label_days)).strftime("%Y-%m-%d %H:%M:%S")

            li10 = label_incident(cur, patient_id, "I10", t0, end)
            ld50 = label_incident(cur, patient_id, "D50", t0, end)
            le03 = label_incident(cur, patient_id, "E03", t0, end)
            print(f"{patient_id}\t{t0}\t{before}\t{after}\t{li10}\t{ld50}\t{le03}")
    finally:
        con.close()


if __name__ == "__main__":
    main()

