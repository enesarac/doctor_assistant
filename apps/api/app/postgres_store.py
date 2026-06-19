from __future__ import annotations

import json
from datetime import datetime
from typing import Any

import psycopg
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb

from .clinical_summary import build_clinical_summary
from .db import get_database_url
from .feature_overlay import apply_manual_event_overlay
from .schemas import AuditLogOut, ClinicalSummary, EventCreate, EventOut, FeatureOut, PredictionHistoryItem, UserOut
from .security import verify_password


class PostgresStore:
    def _connect(self) -> psycopg.Connection:
        return psycopg.connect(get_database_url(), row_factory=dict_row)

    def _normalize_search_query(self, query: str | None) -> str | None:
        if query is None:
            return None
        cleaned = query.strip().upper()
        if not cleaned:
            return None
        return cleaned[:64]

    def _escape_like_prefix(self, value: str) -> str:
        return value.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")

    def search_patients(self, query: str | None, limit: int = 50, offset: int = 0) -> list[dict[str, Any]]:
        where_clause = ""
        params: tuple[Any, ...] = ()
        normalized_query = self._normalize_search_query(query)
        if normalized_query:
            where_clause = "where pf.patient_id like %s"
            params = (f"{self._escape_like_prefix(normalized_query)}%",)
        with self._connect() as conn:
            rows = conn.execute(
                f"""
                with page_ids as (
                  select pf.patient_id
                  from patient_features pf
                  {where_clause}
                  group by pf.patient_id
                  order by pf.patient_id
                  limit %s offset %s
                )
                select
                  p.patient_id,
                  p.display_label,
                  p.first_seen_at,
                  p.last_seen_at,
                  p.age_years,
                  p.blood_type,
                  coalesce(latest.is_stale, false) as is_stale
                from page_ids ids
                join patients p on p.patient_id = ids.patient_id
                left join lateral (
                  select pf.is_stale
                  from patient_features pf
                  where pf.patient_id = p.patient_id
                  order by pf.t0 desc
                  limit 1
                ) latest on true
                order by p.patient_id
                """,
                (*params, limit, offset),
            ).fetchall()
        return [dict(row) for row in rows]

    def count_patients(self, query: str | None) -> int:
        where_clause = ""
        params: tuple[Any, ...] = ()
        normalized_query = self._normalize_search_query(query)
        if normalized_query:
            where_clause = "where pf.patient_id like %s"
            params = (f"{self._escape_like_prefix(normalized_query)}%",)
        with self._connect() as conn:
            row = conn.execute(
                f"""
                select count(distinct pf.patient_id) as total
                from patient_features pf
                {where_clause}
                """,
                params,
            ).fetchone()
        return int(row["total"] or 0)

    def patient_stats(self) -> dict[str, int]:
        with self._connect() as conn:
            row = conn.execute(
                """
                select
                  count(distinct pf.patient_id) as patients_in_panel,
                  count(distinct pf.patient_id) filter (where p.age_years is not null) as with_age,
                  count(distinct pf.patient_id) filter (where p.blood_type is not null) as with_blood_type,
                  count(distinct pf.patient_id) filter (
                    where exists (
                      select 1
                      from events e
                      where e.patient_id = pf.patient_id and e.source = 'imported'
                    )
                  ) as with_imported_events
                from patient_features pf
                join patients p on p.patient_id = pf.patient_id
                """
            ).fetchone()
        return {key: int(value or 0) for key, value in dict(row).items()}

    def get_patient(self, patient_id: str) -> dict[str, Any] | None:
        with self._connect() as conn:
            row = conn.execute(
                """
                select patient_id, display_label, first_seen_at, last_seen_at, age_years, blood_type, demographics_observed_at
                from patients
                where patient_id = %s
                """,
                (patient_id,),
            ).fetchone()
        return dict(row) if row else None

    def latest_feature(self, patient_id: str) -> FeatureOut:
        with self._connect() as conn:
            row = conn.execute(
                """
                select patient_id, t0, feature_version, is_stale, features_json, updated_at
                from patient_features
                where patient_id = %s
                order by t0 desc
                limit 1
                """,
                (patient_id,),
            ).fetchone()
        if row is None:
            raise KeyError(patient_id)
        data = dict(row)
        if isinstance(data["features_json"], str):
            data["features_json"] = json.loads(data["features_json"])
        return FeatureOut(**data)

    def patient_events(self, patient_id: str, limit: int = 500) -> list[EventOut]:
        with self._connect() as conn:
            rows = conn.execute(
                """
                select id, patient_id, event_time, event_type, code, value_num, value_text, unit, refmin, refmax, source
                from events
                where patient_id = %s
                order by event_time desc
                limit %s
                """,
                (patient_id, limit),
            ).fetchall()
        return [EventOut(**dict(row)) for row in rows]

    def clinical_summary(self, patient_id: str) -> ClinicalSummary:
        patient = self.get_patient(patient_id)
        if patient is None:
            raise KeyError(patient_id)
        feature = self.latest_feature(patient_id)
        with self._connect() as conn:
            rows = conn.execute(
                """
                select id, patient_id, event_time, event_type, code, value_num, value_text, unit, refmin, refmax, source
                from events
                where patient_id = %s
                order by event_time desc
                """,
                (patient_id,),
            ).fetchall()
        events = [EventOut(**dict(row)) for row in rows]
        return build_clinical_summary(patient_id, patient, feature, events)

    def add_event(self, patient_id: str, payload: EventCreate, source: str = "manual", mark_stale: bool = True) -> EventOut:
        with self._connect() as conn:
            row = conn.execute(
                """
                insert into events(patient_id, event_time, event_type, code, value_num, value_text, unit, refmin, refmax, source)
                values (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                returning id, patient_id, event_time, event_type, code, value_num, value_text, unit, refmin, refmax, source
                """,
                (
                    patient_id,
                    payload.event_time,
                    payload.event_type,
                    payload.code,
                    payload.value_num,
                    payload.value_text,
                    payload.unit,
                    payload.refmin,
                    payload.refmax,
                    source,
                ),
            ).fetchone()
            if mark_stale:
                conn.execute("update patient_features set is_stale = true, updated_at = now() where patient_id = %s", (patient_id,))
                event_out = EventOut(**dict(row))
                self.add_audit(
                    conn,
                    "manual_event_created",
                    patient_id,
                    "event",
                    str(row["id"]),
                    None,
                    event_out.model_dump(mode="json"),
                )
            conn.commit()
        return EventOut(**dict(row))

    def recompute_features(self, patient_id: str) -> FeatureOut:
        feature = self.latest_feature(patient_id)
        with self._connect() as conn:
            manual_rows = conn.execute(
                """
                select event_time, event_type, code, value_num, value_text, unit
                from events
                where patient_id = %s and source = 'manual'
                order by event_time
                """,
                (patient_id,),
            ).fetchall()
            updated_features = apply_manual_event_overlay(dict(feature.features_json), [dict(row) for row in manual_rows], feature.t0)
            row = conn.execute(
                """
                update patient_features
                set features_json = %s, is_stale = false, updated_at = now()
                where patient_id = %s and t0 = %s
                returning patient_id, t0, feature_version, is_stale, features_json, updated_at
                """,
                (Jsonb(updated_features), patient_id, feature.t0),
            ).fetchone()
            self.add_audit(
                conn,
                "features_recomputed",
                patient_id,
                "patient_features",
                f"{patient_id}:{feature.t0.isoformat()}",
                None,
                {"t0": feature.t0.isoformat()},
            )
            conn.commit()
        return FeatureOut(**dict(row))

    def add_prediction(self, response: Any, created_by: str = "system") -> None:
        with self._connect() as conn:
            for risk in response.risks:
                top_features = [item.model_dump(mode="json") for item in risk.top_features]
                conn.execute(
                    """
                    insert into predictions(
                      patient_id, t0, label, raw_score, calibrated_risk, risk_band,
                      model_version, top_features_json, created_by
                    )
                    values (%s, %s, %s, %s, %s, %s, %s, %s, null)
                    """,
                    (
                        response.patient_id,
                        response.t0,
                        risk.label,
                        risk.raw_score,
                        risk.calibrated_risk,
                        risk.risk_band,
                        response.model_version,
                        Jsonb(top_features),
                    ),
                )
            self.add_audit(
                conn,
                "prediction_created",
                response.patient_id,
                "prediction",
                response.model_version,
                None,
                response.model_dump(mode="json"),
            )
            conn.commit()

    def patient_predictions(self, patient_id: str) -> list[PredictionHistoryItem]:
        with self._connect() as conn:
            rows = conn.execute(
                """
                select
                  p.id, p.patient_id, p.t0, p.label, p.raw_score, p.calibrated_risk,
                  p.risk_band, p.model_version, p.top_features_json,
                  coalesce(u.email, 'system') as created_by,
                  p.created_at
                from predictions p
                left join users u on u.id = p.created_by
                where p.patient_id = %s
                order by p.created_at desc
                limit 100
                """,
                (patient_id,),
            ).fetchall()
        return [PredictionHistoryItem(**dict(row)) for row in rows]

    def list_users(self) -> list[UserOut]:
        with self._connect() as conn:
            rows = conn.execute(
                "select id, email, role, is_active, created_at from users order by created_at desc, id desc limit 100"
            ).fetchall()
        return [UserOut(**dict(row)) for row in rows]

    def user_by_email(self, email: str) -> UserOut | None:
        with self._connect() as conn:
            row = conn.execute(
                "select id, email, role, is_active, created_at from users where email = %s and is_active = true",
                (email,),
            ).fetchone()
        return UserOut(**dict(row)) if row else None

    def authenticate_user(self, email: str, password: str) -> UserOut | None:
        with self._connect() as conn:
            row = conn.execute(
                """
                select id, email, password_hash, role, is_active, created_at
                from users
                where lower(email) = lower(%s) and is_active = true
                """,
                (email,),
            ).fetchone()
        if row is None or not verify_password(password, row["password_hash"]):
            return None
        return UserOut(**{key: row[key] for key in ("id", "email", "role", "is_active", "created_at")})

    def list_audit_logs(self) -> list[AuditLogOut]:
        with self._connect() as conn:
            rows = conn.execute(
                """
                select id, actor_user_id, action, patient_id, entity_type, entity_id, before_json, after_json, created_at
                from audit_logs
                order by created_at desc
                limit 200
                """
            ).fetchall()
        return [AuditLogOut(**dict(row)) for row in rows]

    def record_assistant_interaction(self, patient_id: str, metadata: dict[str, Any]) -> None:
        with self._connect() as conn:
            self.add_audit(
                conn,
                "assistant_chat",
                patient_id,
                "assistant",
                patient_id,
                None,
                metadata,
            )
            conn.commit()

    def add_audit(
        self,
        conn: psycopg.Connection,
        action: str,
        patient_id: str | None,
        entity_type: str,
        entity_id: str | None,
        before_json: dict[str, Any] | None,
        after_json: dict[str, Any] | None,
    ) -> None:
        conn.execute(
            """
            insert into audit_logs(actor_user_id, action, patient_id, entity_type, entity_id, before_json, after_json)
            values (null, %s, %s, %s, %s, %s, %s)
            """,
            (action, patient_id, entity_type, entity_id, Jsonb(before_json), Jsonb(after_json)),
        )
