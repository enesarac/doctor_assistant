from __future__ import annotations

import argparse
import json
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from sklearn.isotonic import IsotonicRegression
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import average_precision_score, brier_score_loss, roc_auc_score
from sklearn.model_selection import StratifiedGroupKFold

from clinical_model_workflow import label_frame, make_model
from train_baseline import LABELS, load_data, prepare_xy


def expected_calibration_error(y_true: np.ndarray, y_prob: np.ndarray, bins: int = 10) -> float:
    edges = np.linspace(0.0, 1.0, bins + 1)
    ece = 0.0
    for i in range(bins):
        lo, hi = edges[i], edges[i + 1]
        mask = (y_prob >= lo) & (y_prob <= hi if i == bins - 1 else y_prob < hi)
        if not mask.any():
            continue
        ece += float(mask.mean()) * abs(float(y_true[mask].mean()) - float(y_prob[mask].mean()))
    return float(ece)


def fit_calibrator(raw_prob: np.ndarray, y_true: np.ndarray) -> tuple[str, object]:
    pos = int(y_true.sum())
    if pos >= 100 and len(y_true) >= 1000:
        calibrator = IsotonicRegression(out_of_bounds="clip")
        calibrator.fit(raw_prob, y_true)
        return "isotonic", calibrator
    calibrator = LogisticRegression(max_iter=1000)
    calibrator.fit(raw_prob.reshape(-1, 1), y_true)
    return "sigmoid", calibrator


def apply_calibrator(calibrator_type: str, calibrator: object, raw_prob: np.ndarray) -> np.ndarray:
    if calibrator_type == "isotonic":
        return np.asarray(calibrator.predict(raw_prob), dtype=float)
    return np.asarray(calibrator.predict_proba(raw_prob.reshape(-1, 1))[:, 1], dtype=float)


def main() -> None:
    ap = argparse.ArgumentParser(description="Train final clinical models and calibration artefacts.")
    ap.add_argument("--data", default="train_full_r2_visit_dx_mt0_clinical_365d.csv")
    ap.add_argument("--workflow-outdir", default="artifacts_full_r2_visit_dx_mt0_clinical")
    ap.add_argument("--outdir", default="artifacts_full_r2_visit_dx_mt0_clinical_calibrated")
    ap.add_argument("--seed", type=int, default=42)
    args = ap.parse_args()

    workflow_outdir = Path(args.workflow_outdir)
    outdir = Path(args.outdir)
    outdir.mkdir(parents=True, exist_ok=True)
    df = load_data(Path(args.data))

    card: dict[str, object] = {
        "data": args.data,
        "workflow_outdir": str(workflow_outdir),
        "rows": int(len(df)),
        "patients": int(df["patient_id"].astype(str).nunique()),
        "split": "first StratifiedGroupKFold fold is calibration holdout",
        "labels": {},
    }

    for label in LABELS:
        selected_path = workflow_outdir / f"selected_features_{label}.json"
        selected = json.loads(selected_path.read_text(encoding="utf-8"))
        feature_cols = selected["accepted_features"]

        df_label = label_frame(df, label)
        X_all, y_all = prepare_xy(df_label, label, "keep", True)
        X = X_all[feature_cols]
        groups = df_label["patient_id"].astype(str).to_numpy()

        sgkf = StratifiedGroupKFold(n_splits=5, shuffle=True, random_state=args.seed)
        train_idx, cal_idx = next(sgkf.split(X, y_all, groups=groups))
        overlap = len(set(groups[train_idx]) & set(groups[cal_idx]))

        model_for_cal = make_model(args.seed)
        model_for_cal.fit(X.iloc[train_idx], y_all[train_idx])
        raw_cal = model_for_cal.predict_proba(X.iloc[cal_idx])[:, 1]
        calibrator_type, calibrator = fit_calibrator(raw_cal, y_all[cal_idx])
        calibrated_cal = np.clip(apply_calibrator(calibrator_type, calibrator, raw_cal), 0.0, 1.0)

        final_model = make_model(args.seed)
        final_model.fit(X, y_all)
        model_path = outdir / f"model_{label}.json"
        final_model.save_model(model_path)
        calibrator_path = outdir / f"calibrator_{label}.joblib"
        joblib.dump({"type": calibrator_type, "model": calibrator}, calibrator_path)

        q70 = float(np.quantile(calibrated_cal, 0.70))
        q90 = float(np.quantile(calibrated_cal, 0.90))
        thresholds = {
            "label": label,
            "low_max_exclusive": q70,
            "medium_min_inclusive": q70,
            "medium_max_exclusive": q90,
            "high_min_inclusive": q90,
        }
        (outdir / f"risk_thresholds_{label}.json").write_text(
            json.dumps(thresholds, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        (outdir / f"selected_features_{label}.json").write_text(
            json.dumps(selected, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )

        metrics = {
            "calibration_n": int(len(cal_idx)),
            "calibration_pos": int(y_all[cal_idx].sum()),
            "calibration_pos_rate": float(y_all[cal_idx].mean()),
            "group_overlap": int(overlap),
            "calibrator_type": calibrator_type,
            "raw_auroc": float(roc_auc_score(y_all[cal_idx], raw_cal)),
            "raw_prauc": float(average_precision_score(y_all[cal_idx], raw_cal)),
            "raw_brier": float(brier_score_loss(y_all[cal_idx], raw_cal)),
            "raw_ece": expected_calibration_error(y_all[cal_idx], raw_cal),
            "calibrated_auroc": float(roc_auc_score(y_all[cal_idx], calibrated_cal)),
            "calibrated_prauc": float(average_precision_score(y_all[cal_idx], calibrated_cal)),
            "calibrated_brier": float(brier_score_loss(y_all[cal_idx], calibrated_cal)),
            "calibrated_ece": expected_calibration_error(y_all[cal_idx], calibrated_cal),
            "risk_thresholds": thresholds,
            "model_path": str(model_path),
            "calibrator_path": str(calibrator_path),
            "n_features": int(len(feature_cols)),
            "accepted_mode": selected["accepted_mode"],
        }
        card["labels"][label] = metrics

    (outdir / "model_card.json").write_text(
        json.dumps(card, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    print(json.dumps(card, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
