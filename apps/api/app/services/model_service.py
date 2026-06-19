from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

from ..constants import MODEL_VERSION, TARGETS
from ..schemas import PredictionRisk, TopFeature


class ModelService:
    def __init__(self) -> None:
        self.artifact_dir = Path(os.getenv("MODEL_ARTIFACT_DIR", "artifacts_full_r2_visit_dx_mt0_clinical_calibrated"))
        self.model_card = self._read_json("model_card.json", default={"labels": {}})
        self.thresholds = {
            label: self._read_json(f"risk_thresholds_label_{label}.json", default={})
            for label in TARGETS
        }
        self.selected_features = {
            label: self._read_json(f"selected_features_label_{label}.json", default={}).get("selected_top_k_features", [])
            for label in TARGETS
        }
        self._models_loaded = False
        self._boosters: dict[str, Any] = {}
        self._calibrators: dict[str, Any] = {}

    def _read_json(self, name: str, default: Any) -> Any:
        path = self.artifact_dir / name
        if not path.exists():
            return default
        return json.loads(path.read_text(encoding="utf-8"))

    def _load_models(self) -> None:
        if self._models_loaded:
            return
        try:
            import joblib
            import xgboost as xgb
        except Exception:
            self._models_loaded = True
            return

        for label in TARGETS:
            model_path = self.artifact_dir / f"model_label_{label}.json"
            calibrator_path = self.artifact_dir / f"calibrator_label_{label}.joblib"
            if model_path.exists() and calibrator_path.exists():
                booster = xgb.Booster()
                booster.load_model(str(model_path))
                self._boosters[label] = booster
                self._calibrators[label] = self._unwrap_calibrator(joblib.load(calibrator_path))
        self._models_loaded = True

    def _unwrap_calibrator(self, calibrator: Any) -> Any:
        if isinstance(calibrator, dict) and "model" in calibrator:
            return calibrator["model"]
        return calibrator

    def predict_all(self, features: dict[str, Any]) -> list[PredictionRisk]:
        self._load_models()
        return [self._predict_label(label, features) for label in TARGETS]

    def _predict_label(self, label: str, features: dict[str, Any]) -> PredictionRisk:
        if label in self._boosters:
            raw_score, calibrated, top_features = self._predict_with_artifact(label, features)
        else:
            raw_score, calibrated = self._predict_demo(label, features)
            top_features = self._top_features(label, features)

        return PredictionRisk(
            label=label,
            description=TARGETS[label],
            raw_score=round(float(raw_score), 6),
            calibrated_risk=round(float(calibrated), 6),
            risk_band=self._risk_band(label, float(calibrated)),
            top_features=top_features,
        )

    def _predict_with_artifact(self, label: str, features: dict[str, Any]) -> tuple[float, float, list[TopFeature]]:
        import numpy as np
        import xgboost as xgb

        selected = self.selected_features[label]
        values = [self._numeric_feature_value(features.get(name), np.nan) for name in selected]
        matrix = xgb.DMatrix(np.array([values], dtype=float), feature_names=selected)
        raw = float(self._boosters[label].predict(matrix)[0])
        calibrator = self._calibrators[label]
        calibrated = float(calibrator.predict([raw])[0])
        return raw, min(max(calibrated, 0.0), 1.0), self._shap_top_features(label, features, matrix)

    def _numeric_feature_value(self, value: Any, default: float) -> float:
        if value is None or value == "" or value == "missing":
            return default
        try:
            return float(value)
        except (TypeError, ValueError):
            return default

    def _predict_demo(self, label: str, features: dict[str, Any]) -> tuple[float, float]:
        base = {"I10": 0.081, "D50": 0.038, "E03": 0.029}[label]
        if label == "I10":
            base += min(float(features.get("dx_count_30d", 0)) / 1000, 0.025)
        if label == "D50" and features.get("lab_FERRITIN_low_lt30_any_365d"):
            base += 0.035
        if label == "E03" and features.get("comorb_thyroid_any_365d"):
            base += 0.018
        calibrated = min(max(base, 0.0), 0.95)
        return calibrated * 1.4, calibrated

    def _risk_band(self, label: str, risk: float) -> str:
        thresholds = self.thresholds.get(label, {})
        high = float(thresholds.get("high_min_inclusive", 0.08))
        medium = float(thresholds.get("medium_min_inclusive", 0.04))
        if risk >= high:
            return "high"
        if risk >= medium:
            return "medium"
        return "low"

    def _top_features(self, label: str, features: dict[str, Any]) -> list[TopFeature]:
        selected = self.selected_features.get(label) or list(features.keys())
        rows = []
        for name in selected:
            if name in features:
                rows.append(TopFeature(feature=name, value=features[name], direction="increase"))
            if len(rows) == 5:
                break
        return rows

    def _shap_top_features(self, label: str, features: dict[str, Any], matrix: Any) -> list[TopFeature]:
        contributions = self._boosters[label].predict(matrix, pred_contribs=True)[0]
        selected = self.selected_features[label]
        rows = []
        for index, name in enumerate(selected):
            shap_value = float(contributions[index])
            rows.append(
                TopFeature(
                    feature=name,
                    value=features.get(name),
                    direction=self._shap_direction(shap_value),
                    shap_value=round(shap_value, 6),
                )
            )
        rows.sort(key=lambda item: abs(item.shap_value or 0.0), reverse=True)
        return rows[:5]

    def _shap_direction(self, shap_value: float) -> str:
        if shap_value > 1e-12:
            return "increase"
        if shap_value < -1e-12:
            return "decrease"
        return "neutral"


model_service = ModelService()
