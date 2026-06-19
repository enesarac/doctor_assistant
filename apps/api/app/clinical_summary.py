from __future__ import annotations

from datetime import datetime, timedelta, timezone
from math import isnan
from typing import Any

from .schemas import ClinicalSummary, ClinicalSummaryItem, EventOut, FeatureOut


WINDOW_DAYS = 365

COMORBIDITY_GROUPS = {
    "diabetes": ("Diyabet", "Diabetes"),
    "thyroid": ("Tiroid hastalığı", "Thyroid disease"),
    "anemia": ("Anemi", "Anemia"),
    "ckd": ("Kronik böbrek hastalığı", "Chronic kidney disease"),
    "heart_failure": ("Kalp yetmezliği", "Heart failure"),
    "ischemic_heart": ("İskemik kalp hastalığı", "Ischemic heart disease"),
    "stroke": ("İnme/serebrovasküler hastalık", "Stroke/cerebrovascular disease"),
    "lipid": ("Lipid bozukluğu", "Lipid disorder"),
    "obesity": ("Obezite", "Obesity"),
    "copd": ("KOAH", "COPD"),
    "malignancy": ("Malignite", "Malignancy"),
    "liver": ("Karaciğer hastalığı", "Liver disease"),
    "depression": ("Depresyon", "Depression"),
}

RX_GROUPS = {
    "iron": ("Demir ilacı", "Iron medication", ("iron", "ferro", "demir")),
    "thyroid": ("Tiroid ilacı", "Thyroid medication", ("thyroid", "levothy", "tiroid")),
    "antihypertensive": (
        "Antihipertansif",
        "Antihypertensive",
        ("antihypertensive", "amlodipine", "losartan", "valsartan", "ramipril", "metoprolol", "antihipertansif"),
    ),
    "statin": ("Statin", "Statin", ("statin", "atorvastatin", "rosuvastatin", "simvastatin")),
    "antidiabetic": ("Antidiyabetik", "Antidiabetic", ("metformin", "insulin", "gliflozin", "gliptin", "antidiabetic")),
    "b12_folate": ("B12/Folat", "B12/Folate", ("b12", "folat", "folic", "folate")),
    "diuretic": ("Diüretik", "Diuretic", ("diuretic", "furosemide", "hydrochlorothiazide", "spironolactone")),
    "antiplatelet": ("Antiplatelet", "Antiplatelet", ("aspirin", "clopidogrel", "antiplatelet")),
}

LAB_GROUPS = {
    "HGB": ("Hemoglobin", "Hemoglobin", ("HGB", "HEMOGLOBIN"), "g/dL"),
    "FERRITIN": ("Ferritin", "Ferritin", ("FERRITIN",), "ng/mL"),
    "MCV": ("MCV", "MCV", ("MCV",), "fL"),
    "TSH": ("TSH", "TSH", ("TSH",), "mIU/L"),
    "FT4": ("Serbest T4", "Free T4", ("FT4", "FREE T4", "SERBEST T4"), None),
    "EGFR": ("eGFR", "eGFR", ("EGFR",), "mL/min/1.73m²"),
    "LDL": ("LDL kolesterol", "LDL cholesterol", ("LDL",), "mg/dL"),
    "TG": ("Trigliserid", "Triglyceride", ("TG", "TRIGLYCERIDE"), "mg/dL"),
    "CHOL": ("Total kolesterol", "Total cholesterol", ("CHOL", "CHOLESTEROL"), "mg/dL"),
    "GLU_FASTING": ("Açlık glukozu", "Fasting glucose", ("GLU_FASTING", "GLUCOSE", "GLUKOZ"), "mg/dL"),
}


def build_clinical_summary(
    patient_id: str,
    patient: dict[str, Any],
    feature: FeatureOut,
    events: list[EventOut],
) -> ClinicalSummary:
    anchor_time = _anchor_time(patient, feature, events)
    window_start = anchor_time - timedelta(days=WINDOW_DAYS)
    window_events = [
        event
        for event in events
        if window_start <= _aware(event.event_time) <= anchor_time
    ]
    features = feature.features_json

    has_raw_events = bool(events)
    if has_raw_events:
        diagnosis_summary = _diagnosis_all_history_from_events(events, window_events) or [
            _item("dx_empty_365d", "Son 365 günde tanı kaydı", "Diagnosis records in the last 365 days", False)
        ]
        lab_summary = _labs_from_events(window_events) or [
            _item("lab_empty", "Son 365 günde laboratuvar kaydı", "Laboratory records in the last 365 days", False)
        ]
        medication_summary = _medication_details_from_events(window_events) or [
            _item("rx_empty", "Son 365 günde reçete grubu", "Medication groups in the last 365 days", False)
        ]
        data_quality = "raw_events"
    else:
        diagnosis_summary = _diagnosis_from_features(features)
        lab_summary = _labs_from_features(features)
        medication_summary = _medications_from_features(features)
        data_quality = "feature_fallback"

    attention_items = _attention_items(lab_summary, features, has_raw_events)

    return ClinicalSummary(
        patient_id=patient_id,
        anchor_time=anchor_time,
        window_days=WINDOW_DAYS,
        data_quality=data_quality,
        generated_at=datetime.now(timezone.utc),
        diagnosis_summary=diagnosis_summary or [_item("diagnosis_empty", "Son 365 günde tanı kaydı", "Diagnosis records in the last 365 days", False)],
        lab_summary=lab_summary or [_item("lab_empty", "Son 365 günde laboratuvar kaydı", "Laboratory records in the last 365 days", False)],
        medication_summary=medication_summary or [_item("rx_empty", "Son 365 günde reçete grubu", "Medication groups in the last 365 days", False)],
        attention_items=attention_items or [
            _item(
                "attention_empty",
                "Öne çıkan uyarı",
                "Highlighted warning",
                None,
                detail_tr="Öne çıkan uyarı yok",
                detail_en="No highlighted warning",
            )
        ],
    )


def _anchor_time(patient: dict[str, Any], feature: FeatureOut, events: list[EventOut]) -> datetime:
    if events:
        return max(_aware(event.event_time) for event in events)
    if patient.get("last_seen_at"):
        return _aware(patient["last_seen_at"])
    return _aware(feature.t0)


def _diagnosis_from_events(events: list[EventOut]) -> list[ClinicalSummaryItem]:
    dx_codes = [event.code.strip().upper() for event in events if event.event_type == "DX" and event.code]
    if not dx_codes:
        return []
    active_groups = _active_comorbidities_from_codes(dx_codes)
    return [
        _item("dx_count_365d", "Son 365 günde tanı kaydı", "Diagnosis records in the last 365 days", len(dx_codes)),
        _item("dx_unique_365d", "Son 365 günde farklı tanı kodu", "Distinct diagnosis codes in the last 365 days", len(set(dx_codes))),
        _item(
            "comorb_active_365d",
            "Aktif komorbidite grubu",
            "Active comorbidity groups",
            len(active_groups),
            detail_tr=_join_group_labels(active_groups, "tr"),
            detail_en=_join_group_labels(active_groups, "en"),
        ),
    ]


def _diagnosis_from_features(features: dict[str, Any]) -> list[ClinicalSummaryItem]:
    items = []
    for key, label_tr, label_en in [
        ("dx_count_365d", "Son 365 günde tanı kaydı", "Diagnosis records in the last 365 days"),
        ("dx_unique_365d", "Son 365 günde farklı tanı kodu", "Distinct diagnosis codes in the last 365 days"),
        ("comorb_total_groups_365d", "Son 365 günde komorbidite grubu", "Comorbidity groups in the last 365 days"),
    ]:
        if _has_value(features.get(key)):
            items.append(_item(key, label_tr, label_en, features[key]))
    active_groups = [group for group in COMORBIDITY_GROUPS if _truthy(features.get(f"comorb_{group}_any_365d"))]
    if active_groups:
        items.append(
            _item(
                "comorb_active_365d",
                "Aktif komorbidite grubu",
                "Active comorbidity groups",
                len(active_groups),
                detail_tr=_join_group_labels(active_groups, "tr"),
                detail_en=_join_group_labels(active_groups, "en"),
            )
        )
    return items


def _labs_from_events(events: list[EventOut]) -> list[ClinicalSummaryItem]:
    lab_events = [event for event in events if event.event_type == "LAB" and event.value_num is not None]
    if not lab_events:
        return []
    items = []
    for group, (label_tr, label_en, aliases, default_unit) in LAB_GROUPS.items():
        matches = [event for event in lab_events if _matches_lab(event.code, aliases)]
        if not matches:
            continue
        latest = max(matches, key=lambda item: _aware(item.event_time))
        status = _lab_status(group, latest.value_num)
        items.append(
            _item(
                f"lab_{group}_last_365d",
                f"Son {label_tr} değeri",
                f"Latest {label_en} value",
                latest.value_num,
                unit=latest.unit or default_unit,
                status=status,
            )
        )
    if not items and lab_events:
        latest = max(lab_events, key=lambda item: _aware(item.event_time))
        items.append(
            _item(
                "lab_other_count_365d",
                "Son 365 günde diğer laboratuvar kaydı",
                "Other laboratory records in the last 365 days",
                len(lab_events),
                detail_tr=f"Son kayıt: {_aware(latest.event_time).date().isoformat()}",
                detail_en=f"Latest record: {_aware(latest.event_time).date().isoformat()}",
            )
        )
    return items[:8]


def _labs_from_features(features: dict[str, Any]) -> list[ClinicalSummaryItem]:
    lab_specs = [
        ("HGB", "Hemoglobin", "Hemoglobin", ["lab_HGB_last_365d", "lab_HGB_min_365d", "lab_HGB_mean_365d"], "g/dL"),
        ("FERRITIN", "Ferritin", "Ferritin", ["lab_FERRITIN_last_365d", "lab_FERRITIN_min_365d"], "ng/mL"),
        ("MCV", "MCV", "MCV", ["lab_MCV_last_365d", "lab_MCV_min_365d"], "fL"),
        ("TSH", "TSH", "TSH", ["lab_TSH_last_365d", "lab_TSH_max_365d"], "mIU/L"),
        ("FT4", "Serbest T4", "Free T4", ["lab_FT4_last_365d"], None),
        ("EGFR", "eGFR", "eGFR", ["lab_EGFR_last_365d", "lab_EGFR_mean_365d"], "mL/min/1.73m²"),
        ("GLU_FASTING", "Açlık glukozu", "Fasting glucose", ["lab_GLU_FASTING_last_365d", "lab_GLU_FASTING_mean_365d"], "mg/dL"),
    ]
    items = []
    for group, label_tr, label_en, keys, unit in lab_specs:
        key, value = _first_feature(features, keys)
        if key:
            items.append(_item(key, f"Son {label_tr} özeti", f"Latest {label_en} summary", value, unit=unit, status=_lab_status(group, _to_float(value))))
    for key, label_tr, label_en in [
        ("lab_FERRITIN_low_lt30_any_365d", "Ferritin 30 altında görülmesi", "Ferritin below 30 observed"),
        ("lab_MCV_low_lt80_any_365d", "MCV 80 altında görülmesi", "MCV below 80 observed"),
        ("lab_TSH_high_gt4_any_365d", "TSH 4 üstünde görülmesi", "TSH above 4 observed"),
        ("lab_EGFR_low_lt60_any_365d", "eGFR 60 altında görülmesi", "eGFR below 60 observed"),
        ("lab_GLU_FASTING_high_ge100_any_365d", "Açlık glukozu 100 veya üstünde görülmesi", "Fasting glucose at or above 100 observed"),
    ]:
        if _truthy(features.get(key)):
            items.append(_item(key, label_tr, label_en, True, status="warning"))
    return items[:8]


def _medications_from_events(events: list[EventOut]) -> list[ClinicalSummaryItem]:
    rx_events = [event for event in events if event.event_type == "RX"]
    if not rx_events:
        return []
    items = []
    for group, (label_tr, label_en, terms) in RX_GROUPS.items():
        matches = [event for event in rx_events if _contains_any(f"{event.code} {event.value_text or ''}", terms)]
        if not matches:
            continue
        latest = max(matches, key=lambda item: _aware(item.event_time))
        items.append(
            _item(
                f"rx_{group}_count_365d",
                f"{label_tr} reçete kaydı",
                f"{label_en} prescription records",
                len(matches),
                detail_tr=f"Son kayıt: {_aware(latest.event_time).date().isoformat()}",
                detail_en=f"Latest record: {_aware(latest.event_time).date().isoformat()}",
            )
        )
    if not items and rx_events:
        latest = max(rx_events, key=lambda item: _aware(item.event_time))
        items.append(
            _item(
                "rx_other_count_365d",
                "Son 365 günde diğer reçete kaydı",
                "Other medication records in the last 365 days",
                len(rx_events),
                detail_tr=f"Son kayıt: {_aware(latest.event_time).date().isoformat()}",
                detail_en=f"Latest record: {_aware(latest.event_time).date().isoformat()}",
            )
        )
    return items


def _medications_from_features(features: dict[str, Any]) -> list[ClinicalSummaryItem]:
    items = []
    for group, (label_tr, label_en, _) in RX_GROUPS.items():
        any_key = f"rx_{group}_any_365d"
        count_key = f"rx_{group}_count_365d"
        active_key = f"rx_{group}_active_months_365d"
        days_key = f"rx_{group}_days_since_last_365d"
        if _truthy(features.get(any_key)) or _truthy(features.get(count_key)):
            value = features.get(count_key) if _has_value(features.get(count_key)) else True
            detail_tr = None
            detail_en = None
            if _has_value(features.get(active_key)):
                detail_tr = f"Aktif ay: {_format_number(features[active_key])}"
                detail_en = f"Active months: {_format_number(features[active_key])}"
            elif _has_value(features.get(days_key)):
                detail_tr = f"Son kayıttan beri gün: {_format_number(features[days_key])}"
                detail_en = f"Days since latest record: {_format_number(features[days_key])}"
            items.append(_item(count_key, f"{label_tr} kullanımı", f"{label_en} use", value, detail_tr=detail_tr, detail_en=detail_en))
    return items


def _medication_details_from_events(events: list[EventOut]) -> list[ClinicalSummaryItem]:
    rx_events = [event for event in events if event.event_type == "RX"]
    if not rx_events:
        return []
    items: list[ClinicalSummaryItem] = []
    seen_codes = set()
    for event in sorted(rx_events, key=lambda item: _aware(item.event_time), reverse=True):
        normalized_code = event.code.strip().casefold()
        if normalized_code in seen_codes:
            continue
        seen_codes.add(normalized_code)
        group_tr, group_en = _medication_group_label(event)
        detail_tr = f"Tarih: {_aware(event.event_time).date().isoformat()}"
        detail_en = f"Date: {_aware(event.event_time).date().isoformat()}"
        if group_tr:
            detail_tr = f"{detail_tr} · Grup: {group_tr}"
            detail_en = f"{detail_en} · Group: {group_en}"
        if event.value_text:
            detail_tr = f"{detail_tr} · Not: {event.value_text}"
            detail_en = f"{detail_en} · Note: {event.value_text}"
        items.append(
            _item(
                f"rx_detail_{event.id}",
                "İlaç / reçete",
                "Medication / prescription",
                event.code,
                detail_tr=detail_tr,
                detail_en=detail_en,
            )
        )
        if len(items) >= 5:
            break
    return items


def _medication_group_label(event: EventOut) -> tuple[str | None, str | None]:
    text = f"{event.code} {event.value_text or ''}"
    for label_tr, label_en, terms in RX_GROUPS.values():
        if _contains_any(text, terms):
            return label_tr, label_en
    return None, None


def _diagnosis_all_history_from_events(events: list[EventOut], window_events: list[EventOut]) -> list[ClinicalSummaryItem]:
    dx_events = [event for event in events if event.event_type == "DX" and event.code]
    window_dx_events = [event for event in window_events if event.event_type == "DX" and event.code]
    dx_codes = [event.code.strip().upper() for event in dx_events]
    window_dx_codes = [event.code.strip().upper() for event in window_dx_events]
    if not dx_codes:
        return []
    active_groups = _active_comorbidities_from_codes(dx_codes)
    items = [
        _item("dx_count_all", "Tüm geçmişte tanı kaydı", "Diagnosis records in full history", len(dx_codes)),
        _item("dx_count_365d", "Son 365 günde tanı kaydı", "Diagnosis records in the last 365 days", len(window_dx_codes)),
        _item("dx_unique_all", "Tüm geçmişte farklı tanı kodu", "Distinct diagnosis codes in full history", len(set(dx_codes))),
        _item("dx_unique_365d", "Son 365 günde farklı tanı kodu", "Distinct diagnosis codes in the last 365 days", len(set(window_dx_codes))),
        _item(
            "comorb_active_all",
            "Aktif komorbidite grubu",
            "Active comorbidity groups",
            len(active_groups),
            detail_tr=_join_group_labels(active_groups, "tr"),
            detail_en=_join_group_labels(active_groups, "en"),
        ),
    ]
    latest_by_code: dict[str, datetime] = {}
    for event in dx_events:
        code = event.code.strip().upper()
        event_time = _aware(event.event_time)
        if code not in latest_by_code or event_time > latest_by_code[code]:
            latest_by_code[code] = event_time
    for code, latest_time in sorted(latest_by_code.items(), key=lambda item: item[1], reverse=True):
        date_text = latest_time.date().isoformat()
        items.append(
            _item(
                f"dx_code_{code}",
                "Tanı kodu",
                "Diagnosis code",
                code,
                detail_tr=f"Son kayıt: {date_text}",
                detail_en=f"Latest record: {date_text}",
            )
        )
    return items


def _attention_items(lab_items: list[ClinicalSummaryItem], features: dict[str, Any], has_raw_events: bool) -> list[ClinicalSummaryItem]:
    items = [
        _item(f"attention_{item.key}", item.label_tr, item.label_en, item.value, item.unit, "warning", item.detail_tr, item.detail_en)
        for item in lab_items
        if item.status == "warning"
    ]
    if not has_raw_events:
        items.append(
            _item(
                "feature_fallback_notice",
                "Ham klinik kayıtlar aktarılmadı",
                "Raw clinical records were not imported",
                None,
                status="info",
                detail_tr="Model özniteliklerinden üretildi",
                detail_en="Feature summary was used",
            )
        )
    if not any(key.startswith("lab_HGB") and _has_value(value) for key, value in features.items()):
        items.append(_item("missing_hgb", "Hemoglobin özeti yok", "No hemoglobin summary", None, status="info"))
    return items[:6]


def _active_comorbidities_from_codes(codes: list[str]) -> list[str]:
    groups = set()
    for code in codes:
        if _icd_between(code, "E10", "E14"):
            groups.add("diabetes")
        if _icd_between(code, "E00", "E07"):
            groups.add("thyroid")
        if _icd_between(code, "D50", "D64"):
            groups.add("anemia")
        if _icd_between(code, "N18", "N19"):
            groups.add("ckd")
        if code.startswith("I50"):
            groups.add("heart_failure")
        if _icd_between(code, "I20", "I25"):
            groups.add("ischemic_heart")
        if _icd_between(code, "I60", "I69"):
            groups.add("stroke")
        if code.startswith("E78"):
            groups.add("lipid")
        if code.startswith("E66"):
            groups.add("obesity")
        if _icd_between(code, "J40", "J47"):
            groups.add("copd")
        if code.startswith("C"):
            groups.add("malignancy")
        if _icd_between(code, "K70", "K77"):
            groups.add("liver")
        if code.startswith("F32") or code.startswith("F33"):
            groups.add("depression")
    return sorted(groups)


def _icd_between(code: str, start: str, end: str) -> bool:
    if not code or code[0] != start[0] or start[0] != end[0]:
        return False
    number = _to_float(code[1:3])
    start_number = _to_float(start[1:3])
    end_number = _to_float(end[1:3])
    return number is not None and start_number is not None and end_number is not None and start_number <= number <= end_number


def _lab_status(group: str, value: float | None) -> str:
    if value is None:
        return "info"
    warning = (
        (group == "HGB" and value < 12)
        or (group == "FERRITIN" and value < 30)
        or (group == "MCV" and value < 80)
        or (group == "TSH" and (value < 0.4 or value > 4))
        or (group == "EGFR" and value < 60)
        or (group == "LDL" and value >= 130)
        or (group == "TG" and value >= 150)
        or (group == "CHOL" and value >= 200)
        or (group == "GLU_FASTING" and value >= 100)
    )
    return "warning" if warning else "normal"


def _item(
    key: str,
    label_tr: str,
    label_en: str,
    value: Any,
    unit: str | None = None,
    status: str = "info",
    detail_tr: str | None = None,
    detail_en: str | None = None,
) -> ClinicalSummaryItem:
    return ClinicalSummaryItem(
        key=key,
        label_tr=label_tr,
        label_en=label_en,
        value=_format_value(value),
        unit=unit,
        status=status,
        detail_tr=detail_tr,
        detail_en=detail_en,
    )


def _join_group_labels(groups: list[str], lang: str) -> str:
    if not groups:
        return "Yok" if lang == "tr" else "None"
    index = 0 if lang == "tr" else 1
    return ", ".join(COMORBIDITY_GROUPS[group][index] for group in groups)


def _first_feature(features: dict[str, Any], keys: list[str]) -> tuple[str | None, Any]:
    for key in keys:
        if _has_value(features.get(key)):
            return key, features[key]
    return None, None


def _matches_lab(code: str, aliases: tuple[str, ...]) -> bool:
    normalized = _normalize(code)
    return any(alias in normalized for alias in aliases)


def _contains_any(value: str, terms: tuple[str, ...]) -> bool:
    normalized = value.lower()
    return any(term.lower() in normalized for term in terms)


def _normalize(value: str) -> str:
    return value.upper().replace(" ", "_").replace("-", "_")


def _truthy(value: Any) -> bool:
    number = _to_float(value)
    if number is not None:
        return number > 0
    return bool(value)


def _has_value(value: Any) -> bool:
    if value is None or value == "":
        return False
    if isinstance(value, float) and isnan(value):
        return False
    return True


def _format_value(value: Any) -> Any:
    if isinstance(value, float):
        if isnan(value):
            return None
        return round(value, 2)
    return value


def _format_number(value: Any) -> str:
    formatted = _format_value(value)
    return str(formatted)


def _to_float(value: Any) -> float | None:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    if isnan(number):
        return None
    return number


def _aware(value: datetime) -> datetime:
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)
