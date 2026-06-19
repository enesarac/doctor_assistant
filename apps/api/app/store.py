from __future__ import annotations

from copy import deepcopy
from datetime import datetime, timezone
from typing import Any

from .clinical_summary import build_clinical_summary
from .constants import MODEL_VERSION
from .feature_overlay import apply_manual_event_overlay
from .schemas import AuditLogOut, ClinicalSummary, EventCreate, EventOut, FeatureOut, PredictionHistoryItem, UserOut
from .security import hash_password, verify_password


def now_utc() -> datetime:
    return datetime.now(timezone.utc)


class DemoStore:
    """Demo store for the first MVP flow.

    PostgreSQL schema and Docker setup are included in this repo; this store keeps
    the API usable before the large CSV/SQLite import is run.
    """

    def __init__(self) -> None:
        created_at = datetime(2026, 6, 1, 9, 0, tzinfo=timezone.utc)
        self.users: list[UserOut] = [
            UserOut(id=1, email="doctor@example.edu", role="doctor", is_active=True, created_at=created_at),
            UserOut(id=2, email="admin@example.edu", role="admin", is_active=True, created_at=created_at),
        ]
        self.password_hashes = {
            "doctor@example.edu": hash_password("demo"),
            "admin@example.edu": hash_password("demo"),
        }
        self.patients: dict[str, dict[str, Any]] = {
            "ANON_000344": {
                "patient_id": "ANON_000344",
                "display_label": "Demo hasta",
                "first_seen_at": datetime(2018, 1, 9, tzinfo=timezone.utc),
                "last_seen_at": datetime(2019, 12, 12, 13, 57, 51, tzinfo=timezone.utc),
                "age_years": 48,
                "blood_type": "A Rh+",
            },
            "ANON_000812": {
                "patient_id": "ANON_000812",
                "display_label": "Yüksek risk demo",
                "first_seen_at": datetime(2018, 4, 20, tzinfo=timezone.utc),
                "last_seen_at": datetime(2020, 1, 7, 10, 15, tzinfo=timezone.utc),
                "age_years": None,
                "blood_type": None,
            },
        }
        self.features: dict[tuple[str, datetime], FeatureOut] = {}
        self.events: list[EventOut] = []
        self.predictions: list[PredictionHistoryItem] = []
        self.audit_logs: list[AuditLogOut] = []
        self._event_id = 1
        self._prediction_id = 1
        self._audit_id = 1
        self._seed()

    def _seed(self) -> None:
        t0 = datetime(2019, 12, 12, 13, 57, 51, tzinfo=timezone.utc)
        features = {
            "lab_EGFR_last_365d": 72.0,
            "lab_EGFR_max_365d": 88.0,
            "dx_count_30d": 8,
            "dx_count_365d": 44,
            "comorb_total_groups_365d": 3,
            "lab_HGB_mean_365d": 12.1,
            "lab_FERRITIN_low_lt30_any_365d": 1,
            "lab_TSH_max_365d": 1.12,
            "comorb_thyroid_any_365d": 1,
            "rx_antihypertensive_days_since_last_365d": 999,
        }
        self.features[("ANON_000344", t0)] = FeatureOut(
            patient_id="ANON_000344",
            t0=t0,
            features_json=features,
            feature_version="clinical_365d_v1",
            is_stale=False,
            updated_at=datetime(2026, 6, 1, 10, 18, tzinfo=timezone.utc),
        )
        for event in [
            EventCreate(event_time=datetime(2019, 12, 12, tzinfo=timezone.utc), event_type="LAB", code="TSH", value_num=1.12, unit="mIU/L"),
            EventCreate(event_time=datetime(2019, 12, 12, tzinfo=timezone.utc), event_type="LAB", code="Ferritin", value_num=5.0, unit="ng/mL"),
            EventCreate(event_time=datetime(2019, 12, 12, tzinfo=timezone.utc), event_type="DX", code="E78", value_text="Lipid bozukluğu"),
            EventCreate(event_time=datetime(2019, 10, 3, tzinfo=timezone.utc), event_type="RX", code="Atorvastatin", value_text="Statin"),
        ]:
            self.add_event("ANON_000344", event, source="imported", mark_stale=False)

    def search_patients(self, query: str | None, limit: int = 50, offset: int = 0) -> list[dict[str, Any]]:
        patient_ids_with_features = {patient_id for patient_id, _ in self.features}
        rows = [self.patients[patient_id] for patient_id in sorted(patient_ids_with_features) if patient_id in self.patients]
        if query:
            rows = [row for row in rows if row["patient_id"].upper().startswith(query.strip().upper())]
        return rows[offset : offset + limit]

    def count_patients(self, query: str | None) -> int:
        patient_ids_with_features = {patient_id for patient_id, _ in self.features}
        rows = [self.patients[patient_id] for patient_id in patient_ids_with_features if patient_id in self.patients]
        if query:
            rows = [row for row in rows if row["patient_id"].upper().startswith(query.strip().upper())]
        return len(rows)

    def get_patient(self, patient_id: str) -> dict[str, Any] | None:
        return self.patients.get(patient_id)

    def patient_stats(self) -> dict[str, int]:
        patient_ids = set(self.patients)
        return {
            "patients_in_panel": len(patient_ids),
            "with_age": sum(1 for patient in self.patients.values() if patient.get("age_years") is not None),
            "with_blood_type": sum(1 for patient in self.patients.values() if patient.get("blood_type")),
            "with_imported_events": len({event.patient_id for event in self.events if event.source == "imported"}),
        }

    def latest_feature(self, patient_id: str) -> FeatureOut:
        candidates = [feature for (pid, _), feature in self.features.items() if pid == patient_id]
        if not candidates:
            raise KeyError(patient_id)
        return max(candidates, key=lambda item: item.t0)

    def patient_events(self, patient_id: str, limit: int = 500) -> list[EventOut]:
        return sorted([event for event in self.events if event.patient_id == patient_id], key=lambda item: item.event_time, reverse=True)[:limit]

    def clinical_summary(self, patient_id: str) -> ClinicalSummary:
        patient = self.get_patient(patient_id)
        if patient is None:
            raise KeyError(patient_id)
        feature = self.latest_feature(patient_id)
        events = self.patient_events(patient_id)
        return build_clinical_summary(patient_id, patient, feature, events)

    def add_event(self, patient_id: str, payload: EventCreate, source: str = "manual", mark_stale: bool = True) -> EventOut:
        event = EventOut(id=self._event_id, patient_id=patient_id, source=source, **payload.model_dump())
        self._event_id += 1
        self.events.append(event)
        if mark_stale:
            self.mark_stale(patient_id, True)
            self.add_audit(1, "manual_event_created", patient_id, "event", str(event.id), None, event.model_dump(mode="json"))
        return event

    def mark_stale(self, patient_id: str, value: bool) -> None:
        for key, feature in list(self.features.items()):
            if key[0] == patient_id:
                self.features[key] = feature.model_copy(update={"is_stale": value, "updated_at": now_utc()})

    def recompute_features(self, patient_id: str) -> FeatureOut:
        feature = self.latest_feature(patient_id)
        manual_events = [
            event.model_dump()
            for event in self.events
            if event.patient_id == patient_id and event.source == "manual"
        ]
        updated_features = apply_manual_event_overlay(deepcopy(feature.features_json), manual_events, feature.t0)
        updated = feature.model_copy(update={"features_json": updated_features, "is_stale": False, "updated_at": now_utc()})
        self.features[(patient_id, feature.t0)] = updated
        self.add_audit(1, "features_recomputed", patient_id, "patient_features", patient_id, None, {"t0": feature.t0.isoformat()})
        return updated

    def add_prediction(self, response: Any, created_by: str = "doctor@example.edu") -> None:
        for risk in response.risks:
            self.predictions.append(
                PredictionHistoryItem(
                    id=self._prediction_id,
                    patient_id=response.patient_id,
                    t0=response.t0,
                    label=risk.label,
                    raw_score=risk.raw_score,
                    calibrated_risk=risk.calibrated_risk,
                    risk_band=risk.risk_band,
                    model_version=MODEL_VERSION,
                    top_features_json=[item.model_dump() for item in risk.top_features],
                    created_by=created_by,
                    created_at=now_utc(),
                )
            )
            self._prediction_id += 1
        self.add_audit(1, "prediction_created", response.patient_id, "prediction", str(self._prediction_id), None, response.model_dump(mode="json"))

    def patient_predictions(self, patient_id: str) -> list[PredictionHistoryItem]:
        return [item for item in self.predictions if item.patient_id == patient_id]

    def list_users(self) -> list[UserOut]:
        return self.users

    def user_by_email(self, email: str) -> UserOut | None:
        return next((item for item in self.users if item.email == email and item.is_active), None)

    def authenticate_user(self, email: str, password: str) -> UserOut | None:
        user = self.user_by_email(email)
        if user is None:
            return None
        password_hash = self.password_hashes.get(user.email)
        if password_hash is None or not verify_password(password, password_hash):
            return None
        return user

    def list_audit_logs(self) -> list[AuditLogOut]:
        return self.audit_logs

    def record_assistant_interaction(self, patient_id: str, metadata: dict[str, Any]) -> None:
        self.add_audit(1, "assistant_chat", patient_id, "assistant", patient_id, None, metadata)

    def add_audit(
        self,
        actor_user_id: int,
        action: str,
        patient_id: str | None,
        entity_type: str,
        entity_id: str | None,
        before_json: dict[str, Any] | None,
        after_json: dict[str, Any] | None,
    ) -> None:
        self.audit_logs.append(
            AuditLogOut(
                id=self._audit_id,
                actor_user_id=actor_user_id,
                action=action,
                patient_id=patient_id,
                entity_type=entity_type,
                entity_id=entity_id,
                before_json=before_json,
                after_json=after_json,
                created_at=now_utc(),
            )
        )
        self._audit_id += 1


store = DemoStore()
