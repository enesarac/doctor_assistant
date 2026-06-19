from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd

try:
    from sklearn.metrics import average_precision_score, roc_auc_score
    from sklearn.model_selection import StratifiedKFold, StratifiedGroupKFold, train_test_split

    _HAS_SKLEARN = True
except Exception:
    _HAS_SKLEARN = False

try:
    from xgboost import XGBClassifier  # type: ignore

    _HAS_XGBOOST = True
except Exception:
    _HAS_XGBOOST = False


LABELS = ["label_I10", "label_D50", "label_E03"]
ID_COLS = ["patient_id", "t0"]
META_COLS = [
    # From dataset_ex_r2.csv; these are not clinical features.
    # "events_in_label_window" is computed using the post-t0 label window and would leak future information.
    "events_in_label_window",
    # "events_before_t0" is safe but is a dataset-quality metadata field; exclude for a cleaner baseline.
    "events_before_t0",
]


def load_data(path: Path) -> pd.DataFrame:
    df = pd.read_csv(path)
    # Treat empty strings as NaN (missing) so model/strategy can decide what to do.
    df = df.replace({"": np.nan})
    return df


def prepare_xy(
    df: pd.DataFrame,
    label: str,
    missing_strategy: str,
    add_missing_indicators: bool,
) -> tuple[pd.DataFrame, np.ndarray]:
    y = df[label].astype(int).to_numpy()
    feature_cols = [c for c in df.columns if c not in ID_COLS + LABELS + META_COLS]
    X = df[feature_cols].copy()
    for c in X.columns:
        X[c] = pd.to_numeric(X[c], errors="coerce")

    X = X.replace([np.inf, -np.inf], np.nan)

    if add_missing_indicators:
        # Add <col>_is_missing indicators for columns that contain missing values.
        miss_cols = [c for c in X.columns if X[c].isna().any()]
        if miss_cols:
            ind = X[miss_cols].isna().astype(np.int8)
            ind.columns = [f"{c}_is_missing" for c in ind.columns]
            X = pd.concat([X, ind], axis=1)

    if missing_strategy == "zero":
        X = X.fillna(0.0)
    elif missing_strategy == "keep":
        # Keep NaN: XGBoost can learn split directions for missing values.
        pass
    else:
        raise ValueError(f"Unknown missing_strategy: {missing_strategy}")
    return X, y


def train_one(X: pd.DataFrame, y: np.ndarray, seed: int) -> XGBClassifier:
    # Small-ish defaults, good for tabular baseline
    model = XGBClassifier(
        n_estimators=400,
        max_depth=4,
        learning_rate=0.05,
        subsample=0.8,
        colsample_bytree=0.8,
        reg_lambda=1.0,
        min_child_weight=1.0,
        scale_pos_weight=1.0,
        objective="binary:logistic",
        eval_metric="logloss",
        random_state=seed,
        n_jobs=0,
    )
    model.fit(X, y)
    return model


def compute_scale_pos_weight_auto(y: np.ndarray) -> float:
    y = y.astype(int)
    pos = int((y == 1).sum())
    neg = int((y == 0).sum())
    if pos <= 0:
        return 1.0
    return float(neg / pos)


def metrics(y_true: np.ndarray, y_score: np.ndarray) -> dict[str, float]:
    out: dict[str, float] = {}
    if len(np.unique(y_true)) < 2:
        out["auroc"] = float("nan")
        out["prauc"] = float("nan")
        return out

    if _HAS_SKLEARN:
        out["auroc"] = float(roc_auc_score(y_true, y_score))
        out["prauc"] = float(average_precision_score(y_true, y_score))
        return out

    # Fallback metrics (no sklearn): AUROC via rank statistic, PR-AUC via average precision
    y_true = y_true.astype(int)
    order = np.argsort(y_score)
    ranks = np.empty_like(order, dtype=float)
    ranks[order] = np.arange(len(y_score), dtype=float) + 1.0
    pos = y_true == 1
    n_pos = float(pos.sum())
    n_neg = float((~pos).sum())
    sum_ranks_pos = float(ranks[pos].sum())
    # Mann–Whitney U -> AUC
    u = sum_ranks_pos - (n_pos * (n_pos + 1.0) / 2.0)
    out["auroc"] = float(u / (n_pos * n_neg)) if n_pos > 0 and n_neg > 0 else float("nan")

    # Average precision
    desc = np.argsort(-y_score)
    y_sorted = y_true[desc]
    tp = np.cumsum(y_sorted == 1)
    fp = np.cumsum(y_sorted == 0)
    precision = tp / np.maximum(1, tp + fp)
    # sum precision at each true positive / n_pos
    out["prauc"] = float((precision[y_sorted == 1].sum() / n_pos) if n_pos > 0 else float("nan"))
    return out


def _sigmoid(z: np.ndarray) -> np.ndarray:
    z = np.clip(z, -50, 50)
    return 1.0 / (1.0 + np.exp(-z))


def train_logreg_numpy(
    X_train: np.ndarray,
    y_train: np.ndarray,
    *,
    seed: int,
    steps: int = 800,
    lr: float = 0.1,
    l2: float = 1.0,
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """
    Simple L2-regularized logistic regression with full-batch gradient descent.
    Returns (w, mean, std) where prediction uses standardized X: (X-mean)/std.
    """
    rng = np.random.default_rng(seed)
    X_train = X_train.astype(np.float32)
    y_train = y_train.astype(np.float32)
    mean = X_train.mean(axis=0, keepdims=True)
    std = X_train.std(axis=0, keepdims=True)
    std = np.where(std < 1e-6, 1.0, std)
    Xs = (X_train - mean) / std

    n, d = Xs.shape
    w = rng.normal(scale=0.01, size=(d + 1,)).astype(np.float32)  # bias + weights
    Xb = np.concatenate([np.ones((n, 1), dtype=np.float32), Xs], axis=1)

    for _ in range(steps):
        p = _sigmoid(Xb @ w)
        grad = (Xb.T @ (p - y_train)) / n
        # L2 only on non-bias weights
        grad[1:] += l2 * w[1:] / n
        w -= lr * grad

    return w, mean.astype(np.float32), std.astype(np.float32)


def predict_logreg_numpy(X: np.ndarray, w: np.ndarray, mean: np.ndarray, std: np.ndarray) -> np.ndarray:
    X = X.astype(np.float32)
    Xs = (X - mean) / std
    Xb = np.concatenate([np.ones((Xs.shape[0], 1), dtype=np.float32), Xs], axis=1)
    return _sigmoid(Xb @ w)


def stratified_kfold_indices(y: np.ndarray, n_splits: int, seed: int) -> list[tuple[np.ndarray, np.ndarray]]:
    """
    Fallback StratifiedKFold without sklearn.
    """
    rng = np.random.default_rng(seed)
    y = y.astype(int)
    pos_idx = np.where(y == 1)[0]
    neg_idx = np.where(y == 0)[0]
    rng.shuffle(pos_idx)
    rng.shuffle(neg_idx)

    pos_folds = np.array_split(pos_idx, n_splits)
    neg_folds = np.array_split(neg_idx, n_splits)

    splits = []
    all_idx = np.arange(len(y))
    for k in range(n_splits):
        test_idx = np.concatenate([pos_folds[k], neg_folds[k]])
        test_mask = np.zeros(len(y), dtype=bool)
        test_mask[test_idx] = True
        train_idx = all_idx[~test_mask]
        splits.append((train_idx, test_idx))
    return splits


def main() -> None:
    ap = argparse.ArgumentParser(description="Train baseline XGBoost models for I10/D50/E03 on joined dataset.")
    ap.add_argument("--data", default="train_ex_r2_365d.csv")
    ap.add_argument("--outdir", default="artifacts_ex_r2")
    ap.add_argument("--test-size", type=float, default=0.25)
    ap.add_argument("--cv-folds", type=int, default=0, help="If >0, run Stratified K-Fold CV with this many folds.")
    ap.add_argument(
        "--missing-strategy",
        choices=["keep", "zero"],
        default="keep",
        help="How to handle missing values in features. 'keep' leaves NaN for XGBoost to handle; 'zero' fills NaN with 0 (legacy).",
    )
    ap.add_argument(
        "--add-missing-indicators",
        action="store_true",
        help="If set, add <col>_is_missing indicator columns for features that have NaN values.",
    )
    ap.add_argument(
        "--scale-pos-weight",
        default="off",
        help="XGBoost only: 'off', 'auto' (=neg/pos per fold), or a float value like 10.5",
    )
    ap.add_argument("--seed", type=int, default=42)
    args = ap.parse_args()

    data_path = Path(args.data)
    outdir = Path(args.outdir)
    outdir.mkdir(parents=True, exist_ok=True)

    df = load_data(data_path)
    patient_ids = df["patient_id"].astype(str).to_numpy()
    unique_pids = np.unique(patient_ids)

    report: dict[str, object] = {
        "data": str(data_path),
        "rows": int(len(df)),
        "patients": int(len(unique_pids)),
        "split": None,
        "cv": None,
        "xgb_scale_pos_weight": args.scale_pos_weight,
        "missing_strategy": args.missing_strategy,
        "add_missing_indicators": bool(args.add_missing_indicators),
        "labels": {},
    }

    for label in LABELS:
        df_label = df.copy()
        # Multiple-t0 per-label mode can write blank labels (or NaN after CSV load); drop them for this label's training.
        df_label = df_label[df_label[label].notna()]
        if df_label[label].dtype == object:
            df_label = df_label[df_label[label].astype(str).str.strip().str.len() > 0]
        missing_strategy = args.missing_strategy
        # If we don't have XGBoost, the numpy logistic regression fallback can't handle NaNs.
        if not _HAS_XGBOOST and missing_strategy == "keep":
            missing_strategy = "zero"
        X, y = prepare_xy(df_label, label, missing_strategy, bool(args.add_missing_indicators))
        if args.cv_folds and args.cv_folds > 1:
            if _HAS_SKLEARN:
                groups = df_label["patient_id"].astype(str).to_numpy()
                # Use group-aware split if multiple rows per patient exist. Safe even if 1 row/patient.
                sgkf = StratifiedGroupKFold(n_splits=args.cv_folds, shuffle=True, random_state=args.seed)
                skf_splits = list(sgkf.split(X, y, groups=groups))
            else:
                skf_splits = stratified_kfold_indices(y, args.cv_folds, args.seed)
            fold_reports = []
            aurocs = []
            praucs = []
            for fold_idx, (train_idx, test_idx) in enumerate(skf_splits, start=1):
                X_train = X.iloc[train_idx]
                y_train = y[train_idx]
                X_test = X.iloc[test_idx]
                y_test = y[test_idx]

                if _HAS_XGBOOST:
                    model = train_one(X_train, y_train, seed=args.seed + fold_idx)
                    spw: float
                    if args.scale_pos_weight == "auto":
                        spw = compute_scale_pos_weight_auto(y_train)
                    elif args.scale_pos_weight == "off":
                        spw = 1.0
                    else:
                        spw = float(args.scale_pos_weight)
                    model.set_params(scale_pos_weight=spw)
                    model.fit(X_train, y_train)
                    p_test = model.predict_proba(X_test)[:, 1]
                else:
                    w, mean, std = train_logreg_numpy(
                        X_train.to_numpy(),
                        y_train,
                        seed=args.seed + fold_idx,
                    )
                    p_test = predict_logreg_numpy(X_test.to_numpy(), w, mean, std)
                    spw = float("nan")
                m = metrics(y_test, p_test)
                fold_reports.append(
                    {
                        "fold": fold_idx,
                        "test_n": int(len(y_test)),
                        "test_pos": int(y_test.sum()),
                        "test_pos_rate": float(y_test.mean() if len(y_test) else 0.0),
                        "scale_pos_weight": spw,
                        **m,
                    },
                )
                if not np.isnan(m.get("auroc", float("nan"))):
                    aurocs.append(m["auroc"])
                if not np.isnan(m.get("prauc", float("nan"))):
                    praucs.append(m["prauc"])

            label_report = {
                "cv_folds": int(args.cv_folds),
                "folds": fold_reports,
                "auroc_mean": float(np.mean(aurocs)) if aurocs else float("nan"),
                "auroc_std": float(np.std(aurocs)) if aurocs else float("nan"),
                "prauc_mean": float(np.mean(praucs)) if praucs else float("nan"),
                "prauc_std": float(np.std(praucs)) if praucs else float("nan"),
            }
            report["labels"][label] = label_report
            report["cv"] = {"folds": int(args.cv_folds), "type": "StratifiedGroupKFold" if _HAS_SKLEARN else "StratifiedKFold"}
        else:
            # Single holdout split by patient_id (safe even if later we add multiple rows per patient)
            if not _HAS_SKLEARN:
                raise SystemExit("Holdout split requires sklearn; use --cv-folds with the numpy fallback.")
            train_pids, test_pids = train_test_split(unique_pids, test_size=args.test_size, random_state=args.seed)
            train_mask = np.isin(patient_ids, train_pids)
            test_mask = np.isin(patient_ids, test_pids)
            report["split"] = {"train_patients": int(len(train_pids)), "test_patients": int(len(test_pids))}

            X_train, y_train = X[train_mask], y[train_mask]
            X_test, y_test = X[test_mask], y[test_mask]

            if not _HAS_XGBOOST:
                raise SystemExit("Holdout training requires xgboost; use --cv-folds with the numpy fallback.")
            model = train_one(X_train, y_train, seed=args.seed)
            if args.scale_pos_weight == "auto":
                spw = compute_scale_pos_weight_auto(y_train)
            elif args.scale_pos_weight == "off":
                spw = 1.0
            else:
                spw = float(args.scale_pos_weight)
            model.set_params(scale_pos_weight=spw)
            model.fit(X_train, y_train)
            p_train = model.predict_proba(X_train)[:, 1]
            p_test = model.predict_proba(X_test)[:, 1]

            label_report = {
                "train": {
                    "n": int(len(y_train)),
                    "pos": int(y_train.sum()),
                    "pos_rate": float(y_train.mean() if len(y_train) else 0.0),
                    **metrics(y_train, p_train),
                },
                "test": {
                    "n": int(len(y_test)),
                    "pos": int(y_test.sum()),
                    "pos_rate": float(y_test.mean() if len(y_test) else 0.0),
                    **metrics(y_test, p_test),
                },
            }
            report["labels"][label] = label_report

            model_path = outdir / f"{label}.xgb.json"
            model.save_model(model_path)

            # Save feature importances for quick inspection
            imp = model.get_booster().get_score(importance_type="gain")
            imp_path = outdir / f"{label}.feature_gain.json"
            imp_sorted = dict(sorted(imp.items(), key=lambda kv: kv[1], reverse=True))
            imp_path.write_text(json.dumps(imp_sorted, ensure_ascii=False, indent=2), encoding="utf-8")

    (outdir / "report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
