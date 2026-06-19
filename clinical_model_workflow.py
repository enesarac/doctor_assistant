from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.model_selection import StratifiedGroupKFold
from xgboost import DMatrix, XGBClassifier

from train_baseline import LABELS, load_data, metrics, prepare_xy


BASELINE_AUROC = {
    "label_I10": 0.7367,
    "label_D50": 0.7079,
    "label_E03": 0.6971,
}


def make_model(seed: int) -> XGBClassifier:
    return XGBClassifier(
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


def label_frame(df: pd.DataFrame, label: str) -> pd.DataFrame:
    df_label = df[df[label].notna()].copy()
    if df_label[label].dtype == object:
        df_label = df_label[df_label[label].astype(str).str.strip().str.len() > 0]
    return df_label


def run_group_cv(
    X: pd.DataFrame,
    y: np.ndarray,
    groups: np.ndarray,
    *,
    cv_folds: int,
    seed: int,
) -> dict[str, object]:
    sgkf = StratifiedGroupKFold(n_splits=cv_folds, shuffle=True, random_state=seed)
    fold_reports = []
    aurocs = []
    praucs = []
    overlaps = []
    for fold_idx, (train_idx, test_idx) in enumerate(sgkf.split(X, y, groups=groups), start=1):
        train_groups = set(groups[train_idx])
        test_groups = set(groups[test_idx])
        overlaps.append(len(train_groups & test_groups))

        model = make_model(seed + fold_idx)
        model.fit(X.iloc[train_idx], y[train_idx])
        p_test = model.predict_proba(X.iloc[test_idx])[:, 1]
        m = metrics(y[test_idx], p_test)
        fold_reports.append(
            {
                "fold": int(fold_idx),
                "test_n": int(len(test_idx)),
                "test_pos": int(y[test_idx].sum()),
                "test_pos_rate": float(y[test_idx].mean()),
                "group_overlap": int(overlaps[-1]),
                **m,
            },
        )
        if not np.isnan(m.get("auroc", float("nan"))):
            aurocs.append(m["auroc"])
        if not np.isnan(m.get("prauc", float("nan"))):
            praucs.append(m["prauc"])

    return {
        "cv_folds": int(cv_folds),
        "folds": fold_reports,
        "max_group_overlap": int(max(overlaps) if overlaps else 0),
        "auroc_mean": float(np.mean(aurocs)) if aurocs else float("nan"),
        "auroc_std": float(np.std(aurocs)) if aurocs else float("nan"),
        "prauc_mean": float(np.mean(praucs)) if praucs else float("nan"),
        "prauc_std": float(np.std(praucs)) if praucs else float("nan"),
    }


def stratified_sample_indices(y: np.ndarray, max_rows: int, seed: int) -> np.ndarray:
    if len(y) <= max_rows:
        return np.arange(len(y))
    rng = np.random.default_rng(seed)
    pos_idx = np.where(y == 1)[0]
    neg_idx = np.where(y == 0)[0]
    pos_take = min(len(pos_idx), max(1, int(round(max_rows * len(pos_idx) / len(y)))))
    neg_take = max_rows - pos_take
    pos_sample = rng.choice(pos_idx, size=pos_take, replace=False)
    neg_sample = rng.choice(neg_idx, size=neg_take, replace=False)
    sample = np.concatenate([pos_sample, neg_sample])
    rng.shuffle(sample)
    return sample


def feature_family_warning(label: str, feature: str) -> str:
    f = feature.lower()
    if label == "label_I10" and ("hypertensive" in f or "heart" in f):
        return "review_i10_related"
    if label == "label_D50" and ("anemia" in f or "hgb" in f or "ferritin" in f or "iron" in f or "mcv" in f):
        return "review_d50_related"
    if label == "label_E03" and ("thyroid" in f or "tsh" in f or "ft4" in f or "ft3" in f):
        return "review_e03_related"
    return ""


def shap_importance(
    X: pd.DataFrame,
    y: np.ndarray,
    *,
    label: str,
    seed: int,
    max_rows: int,
) -> pd.DataFrame:
    model = make_model(seed)
    model.fit(X, y)
    sample_idx = stratified_sample_indices(y, max_rows=max_rows, seed=seed)
    sample_X = X.iloc[sample_idx]
    contribs = model.get_booster().predict(
        DMatrix(sample_X, feature_names=list(X.columns)),
        pred_contribs=True,
    )
    mean_abs = np.abs(contribs[:, :-1]).mean(axis=0)
    out = pd.DataFrame(
        {
            "feature": list(X.columns),
            "mean_abs_shap": mean_abs,
            "review_flag": [feature_family_warning(label, c) for c in X.columns],
        },
    )
    return out.sort_values("mean_abs_shap", ascending=False).reset_index(drop=True)


def main() -> None:
    ap = argparse.ArgumentParser(description="Run clinical feature CV, SHAP feature selection, and selected-feature CV.")
    ap.add_argument("--data", default="train_full_r2_visit_dx_mt0_clinical_365d.csv")
    ap.add_argument("--outdir", default="artifacts_full_r2_visit_dx_mt0_clinical")
    ap.add_argument("--cv-folds", type=int, default=5)
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--top-k", type=int, default=150)
    ap.add_argument("--shap-max-rows", type=int, default=20_000)
    args = ap.parse_args()

    outdir = Path(args.outdir)
    outdir.mkdir(parents=True, exist_ok=True)
    df = load_data(Path(args.data))

    full_report: dict[str, object] = {
        "data": args.data,
        "rows": int(len(df)),
        "patients": int(df["patient_id"].astype(str).nunique()),
        "cv": {"folds": int(args.cv_folds), "type": "StratifiedGroupKFold"},
        "missing_strategy": "keep",
        "add_missing_indicators": True,
        "baseline_auroc": BASELINE_AUROC,
        "labels": {},
    }
    selected_report = {
        **{k: v for k, v in full_report.items() if k != "labels"},
        "top_k": int(args.top_k),
        "acceptance_rule": {"max_auroc_drop": 0.002, "max_prauc_drop": 0.002},
        "labels": {},
    }

    for label in LABELS:
        df_label = label_frame(df, label)
        X, y = prepare_xy(df_label, label, "keep", True)
        groups = df_label["patient_id"].astype(str).to_numpy()

        label_full = run_group_cv(X, y, groups, cv_folds=args.cv_folds, seed=args.seed)
        full_report["labels"][label] = {
            "usable_rows": int(len(df_label)),
            "positive_rows": int(y.sum()),
            "positive_rate": float(y.mean()),
            **label_full,
        }

        importance = shap_importance(X, y, label=label, seed=args.seed, max_rows=args.shap_max_rows)
        importance.to_csv(outdir / f"feature_importance_{label}.csv", index=False)
        top_features = importance["feature"].head(args.top_k).tolist()

        label_selected = run_group_cv(
            X[top_features],
            y,
            groups,
            cv_folds=args.cv_folds,
            seed=args.seed,
        )
        auroc_drop = label_full["auroc_mean"] - label_selected["auroc_mean"]
        prauc_drop = label_full["prauc_mean"] - label_selected["prauc_mean"]
        accepted = auroc_drop <= 0.002 and prauc_drop <= 0.002
        accepted_features = top_features if accepted else list(X.columns)
        selected_payload = {
            "label": label,
            "top_k": int(args.top_k),
            "selected_top_k_features": top_features,
            "accepted": bool(accepted),
            "accepted_mode": "selected_top_k" if accepted else "full_feature_set",
            "accepted_features": accepted_features,
            "full_metrics": {
                "auroc_mean": label_full["auroc_mean"],
                "prauc_mean": label_full["prauc_mean"],
            },
            "selected_metrics": {
                "auroc_mean": label_selected["auroc_mean"],
                "prauc_mean": label_selected["prauc_mean"],
            },
            "metric_delta_selected_minus_full": {
                "auroc": label_selected["auroc_mean"] - label_full["auroc_mean"],
                "prauc": label_selected["prauc_mean"] - label_full["prauc_mean"],
            },
        }
        (outdir / f"selected_features_{label}.json").write_text(
            json.dumps(selected_payload, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        selected_report["labels"][label] = {
            "usable_rows": int(len(df_label)),
            "positive_rows": int(y.sum()),
            "positive_rate": float(y.mean()),
            "accepted": bool(accepted),
            "accepted_mode": selected_payload["accepted_mode"],
            "n_accepted_features": int(len(accepted_features)),
            **label_selected,
        }

    (outdir / "cv_report_clinical_full.json").write_text(
        json.dumps(full_report, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    (outdir / "cv_report_clinical_selected.json").write_text(
        json.dumps(selected_report, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    print(json.dumps({"full": full_report, "selected": selected_report}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
