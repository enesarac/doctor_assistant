from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.metrics import average_precision_score, roc_auc_score
from sklearn.model_selection import StratifiedKFold
from xgboost import XGBClassifier

# Keep consistent with train_baseline.py
LABELS = ["label_I10", "label_D50", "label_E03"]
ID_COLS = ["patient_id", "t0"]
META_COLS = [
    # Derived from post-t0 window => leakage
    "events_in_label_window",
    # Dataset-quality metadata (safe but not clinical)
    "events_before_t0",
]


def load_xy(df: pd.DataFrame, label: str) -> tuple[np.ndarray, np.ndarray, list[str]]:
    y = df[label].astype(int).to_numpy()
    feature_cols = [c for c in df.columns if c not in ID_COLS + LABELS + META_COLS]
    X = df[feature_cols].copy()
    for c in X.columns:
        X[c] = pd.to_numeric(X[c], errors="coerce")
    X = X.fillna(0.0)
    return X.to_numpy(dtype=np.float32), y, feature_cols


def score_cv(
    *,
    X: np.ndarray,
    y: np.ndarray,
    params: dict,
    folds: int,
    seed: int,
) -> dict:
    skf = StratifiedKFold(n_splits=folds, shuffle=True, random_state=seed)
    aurocs: list[float] = []
    praucs: list[float] = []
    for fold_idx, (train_idx, test_idx) in enumerate(skf.split(X, y), start=1):
        X_train, y_train = X[train_idx], y[train_idx]
        X_test, y_test = X[test_idx], y[test_idx]

        model = XGBClassifier(
            objective="binary:logistic",
            eval_metric="logloss",
            tree_method="hist",
            random_state=seed + fold_idx,
            n_jobs=0,
            **params,
        )
        model.fit(X_train, y_train)
        p = model.predict_proba(X_test)[:, 1]
        aurocs.append(float(roc_auc_score(y_test, p)))
        praucs.append(float(average_precision_score(y_test, p)))

    return {
        "auroc_mean": float(np.mean(aurocs)),
        "auroc_std": float(np.std(aurocs)),
        "prauc_mean": float(np.mean(praucs)),
        "prauc_std": float(np.std(praucs)),
        "fold_aurocs": aurocs,
        "fold_praucs": praucs,
    }


def main() -> None:
    ap = argparse.ArgumentParser(description="Small grid hyperparameter search for XGBoost on our 3-label setup.")
    ap.add_argument("--data", default="train_full_r2_visit_dx_365d.csv")
    ap.add_argument("--outdir", default="artifacts_hyperparam_xgb")
    ap.add_argument("--folds", type=int, default=5)
    ap.add_argument("--seed", type=int, default=42)
    args = ap.parse_args()

    data_path = Path(args.data)
    outdir = Path(args.outdir)
    outdir.mkdir(parents=True, exist_ok=True)

    df = pd.read_csv(data_path).replace({"": np.nan})

    # A compact grid (16 combos): varied depth/regularization/sampling.
    grid: list[dict] = []
    for max_depth in (3, 4):
        for min_child_weight in (1.0, 5.0):
            for subsample in (0.8, 1.0):
                for colsample_bytree in (0.8, 1.0):
                    grid.append(
                        {
                            "n_estimators": 700,
                            "learning_rate": 0.05,
                            "max_depth": max_depth,
                            "min_child_weight": min_child_weight,
                            "subsample": subsample,
                            "colsample_bytree": colsample_bytree,
                            "reg_lambda": 1.0,
                        },
                    )

    report: dict[str, object] = {
        "data": str(data_path),
        "rows": int(len(df)),
        "folds": int(args.folds),
        "grid_size": int(len(grid)),
        "labels": {},
    }

    for label in LABELS:
        X, y, feature_cols = load_xy(df, label)
        label_results = []
        for idx, params in enumerate(grid, start=1):
            scores = score_cv(X=X, y=y, params=params, folds=args.folds, seed=args.seed)
            label_results.append({"grid_index": idx, "params": params, **scores})
            print(
                f"{label} [{idx}/{len(grid)}] "
                f"AUROC={scores['auroc_mean']:.4f}±{scores['auroc_std']:.4f} "
                f"PRAUC={scores['prauc_mean']:.4f}±{scores['prauc_std']:.4f}",
            )

        # Sort best by AUROC mean, then PR-AUC mean
        label_results.sort(key=lambda r: (r["auroc_mean"], r["prauc_mean"]), reverse=True)
        report["labels"][label] = {
            "top_by_auroc": label_results[:10],
            "all_results_count": len(label_results),
        }

        (outdir / f"{label}.top10.json").write_text(
            json.dumps(label_results[:10], ensure_ascii=False, indent=2),
            encoding="utf-8",
        )

    (outdir / "report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    (outdir / "feature_cols.json").write_text(json.dumps(feature_cols, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\nWrote: {outdir / 'report.json'}")


if __name__ == "__main__":
    main()

