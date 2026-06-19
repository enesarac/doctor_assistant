from __future__ import annotations

import argparse
import csv


def main() -> None:
    ap = argparse.ArgumentParser(description="Join dataset (labels) with extracted features on (patient_id,t0).")
    ap.add_argument("--dataset", default="dataset_ex_r2.csv")
    ap.add_argument("--features", default="features_ex_r2_365d.csv")
    ap.add_argument("--out", default="train_ex_r2_365d.csv")
    args = ap.parse_args()

    with open(args.dataset, "r", encoding="utf-8", newline="") as f:
        ds_rows = list(csv.DictReader(f))

    with open(args.features, "r", encoding="utf-8", newline="") as f:
        feat_rows = list(csv.DictReader(f))

    feat_map: dict[tuple[str, str], dict[str, str]] = {}
    for r in feat_rows:
        key = (r.get("patient_id", ""), r.get("t0", ""))
        feat_map[key] = r

    out_rows: list[dict[str, str]] = []
    missing_features = 0
    for r in ds_rows:
        key = (r.get("patient_id", ""), r.get("t0", ""))
        feat = feat_map.get(key)
        if feat is None:
            missing_features += 1
            continue
        merged = dict(feat)
        for k, v in r.items():
            if k in ("patient_id", "t0"):
                continue
            merged[k] = v
        out_rows.append(merged)

    fieldnames = sorted({k for r in out_rows for k in r.keys()})
    with open(args.out, "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fieldnames)
        w.writeheader()
        w.writerows(out_rows)

    print("dataset_rows:", len(ds_rows))
    print("feature_rows:", len(feat_rows))
    print("joined_rows:", len(out_rows))
    print("missing_features:", missing_features)
    print("out:", args.out)


if __name__ == "__main__":
    main()

