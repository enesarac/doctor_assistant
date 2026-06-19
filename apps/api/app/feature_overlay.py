from __future__ import annotations

import math
import re
from datetime import datetime, timedelta, timezone
from typing import Any

BASE_FEATURES_KEY = "__manual_overlay_base_features"
EVENT_COUNT_KEY = "__manual_overlay_event_count"

WINDOWS = (30, 90, 180, 365)

LAB_GROUP_ALIASES = {
    "HGB": "HGB",
    "HEMOGLOBIN": "HGB",
    "MCV": "MCV",
    "RDW": "RDW_CV",
    "RDW_CV": "RDW_CV",
    "FERRITIN": "FERRITIN",
    "IRON": "IRON",
    "TSH": "TSH",
    "FT4": "FT4",
    "EGFR": "EGFR",
    "CREATININE": "CREATININE",
    "LDL": "CHOL_LDL",
    "TG": "TRIGLYCERIDE",
    "TRIGLYCERIDE": "TRIGLYCERIDE",
    "CHOL": "CHOL_TOTAL",
    "CHOL_TOTAL": "CHOL_TOTAL",
    "GLU_FASTING": "GLU_FASTING",
}

COMORBIDITY_RANGES = {
    "diabetes": [("E", 10, 14)],
    "thyroid": [("E", 0, 7)],
    "anemia": [("D", 50, 64)],
    "ckd": [("N", 18, 19)],
    "heart_failure": [("I", 50, 50)],
    "ischemic_heart": [("I", 20, 25)],
    "stroke": [("I", 60, 69)],
    "lipid": [("E", 78, 78)],
    "obesity": [("E", 66, 66)],
    "copd": [("J", 40, 47)],
    "malignancy": [("C", 0, 97)],
    "liver": [("K", 70, 77)],
    "depression": [("F", 32, 33)],
}

RX_GROUP_ALIASES = {
    "IRON": "rx_iron",
    "THYROID": "rx_thyroid",
    "ANTIHYPERTENSIVE": "rx_antihypertensive",
    "STATIN": "rx_statin",
    "ANTIDIABETIC": "rx_antidiabetic",
    "B12_FOLATE": "rx_b12_folate",
    "DIURETIC": "rx_diuretic",
    "ANTIPLATELET": "rx_antiplatelet",
}

RX_PATTERNS = {
    "rx_iron": re.compile(r"FERRO|FERRUM|TARDYFERON|DEMIR|IRON", re.IGNORECASE),
    "rx_thyroid": re.compile(r"EUTHYROX|LEVOTIRON|LEVOTIROKS|LEVOTHYROX|THYRO", re.IGNORECASE),
    "rx_antihypertensive": re.compile(r"AMLODIP|RAMIPRIL|LOSARTAN|VALSARTAN|BISOPROLOL|METOPROLOL|ANTIHYPERTENSIVE", re.IGNORECASE),
    "rx_statin": re.compile(r"ATORVASTATIN|ROSUVASTATIN|SIMVASTATIN|PRAVASTATIN|STATIN", re.IGNORECASE),
    "rx_antidiabetic": re.compile(r"METFORMIN|INSULIN|GLIFOR|GLUCOPHAGE|ANTIDIABETIC", re.IGNORECASE),
    "rx_b12_folate": re.compile(r"B12|FOLIK|FOLIC|FOLAT", re.IGNORECASE),
    "rx_diuretic": re.compile(r"FUROSEMID|LASIX|HIDROKLOROTIAZID|DIURETIC", re.IGNORECASE),
    "rx_antiplatelet": re.compile(r"ASPIRIN|CLOPIDOGREL|ANTIPLATELET", re.IGNORECASE),
}


def apply_manual_event_overlay(features: dict[str, Any], events: list[dict[str, Any]], t0: datetime) -> dict[str, Any]:
    base_features = _base_features(features)
    updated = dict(base_features)
    t0 = _aware(t0)
    manual_events = sorted((_normalize_event(event, t0) for event in events), key=lambda item: item["effective_time"])

    _overlay_dx(updated, manual_events, t0)
    _overlay_rx(updated, manual_events, t0)
    _overlay_labs(updated, manual_events, t0)
    updated["manual_event_count_365d"] = sum(1 for event in manual_events if _in_window(event["effective_time"], t0, 365))
    updated[BASE_FEATURES_KEY] = base_features
    updated[EVENT_COUNT_KEY] = len(manual_events)
    return updated


def _base_features(features: dict[str, Any]) -> dict[str, Any]:
    if isinstance(features.get(BASE_FEATURES_KEY), dict):
        return dict(features[BASE_FEATURES_KEY])
    return {key: value for key, value in features.items() if not key.startswith("__manual_overlay_")}


def _normalize_event(event: dict[str, Any], t0: datetime) -> dict[str, Any]:
    event_time = _aware(event["event_time"])
    effective_time = min(event_time, t0)
    return {**event, "event_time": event_time, "effective_time": effective_time}


def _aware(value: datetime) -> datetime:
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


def _in_window(event_time: datetime, t0: datetime, days: int) -> bool:
    return t0 - timedelta(days=days) <= event_time <= t0


def _num(value: Any) -> float | None:
    if value is None or value == "":
        return None
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if math.isfinite(number) else None


def _int(value: Any) -> int:
    number = _num(value)
    return int(number) if number is not None else 0


def _set_number(features: dict[str, Any], key: str, value: float | int | None) -> None:
    features[key] = None if value is None else float(f"{value:.6g}")


def _inc(features: dict[str, Any], key: str, amount: int = 1) -> None:
    features[key] = _int(features.get(key)) + amount


def _norm_code(code: str | None) -> str:
    return (code or "").strip().upper().replace(".", "")


def _icd_groups(code: str | None) -> list[str]:
    match = re.match(r"^([A-Z])(\d{2})", _norm_code(code))
    if not match:
        return []
    letter, number = match.group(1), int(match.group(2))
    groups = []
    for group, ranges in COMORBIDITY_RANGES.items():
        if any(letter == range_letter and start <= number <= end for range_letter, start, end in ranges):
            groups.append(group)
    return groups


def _overlay_dx(features: dict[str, Any], events: list[dict[str, Any]], t0: datetime) -> None:
    manual_unique: dict[int, set[str]] = {window: set() for window in WINDOWS}
    groups_365: set[str] = set()
    for event in events:
        if event["event_type"] != "DX":
            continue
        code = _norm_code(event["code"])
        for window in WINDOWS:
            if _in_window(event["effective_time"], t0, window):
                _inc(features, f"dx_count_{window}d")
                if code:
                    manual_unique[window].add(code)
                for group in _icd_groups(code):
                    features[f"comorb_{group}_any_{window}d"] = 1
        if _in_window(event["effective_time"], t0, 365):
            groups_365.update(_icd_groups(code))

    for window, codes in manual_unique.items():
        if codes:
            _inc(features, f"dx_unique_{window}d", len(codes))
    for group in groups_365:
        if _int(features.get(f"comorb_{group}_count_365d")) == 0:
            _inc(features, "comorb_total_groups_365d")
        _inc(features, f"comorb_{group}_count_365d")


def _rx_group(event: dict[str, Any]) -> str | None:
    text = f"{event.get('code') or ''} {event.get('value_text') or ''}"
    alias = RX_GROUP_ALIASES.get(_norm_code(event.get("code")))
    if alias:
        return alias
    for group, pattern in RX_PATTERNS.items():
        if pattern.search(text):
            return group
    return None


def _overlay_rx(features: dict[str, Any], events: list[dict[str, Any]], t0: datetime) -> None:
    active_months: dict[str, set[str]] = {}
    last_seen: dict[str, datetime] = {}
    for event in events:
        if event["event_type"] != "RX":
            continue
        group = _rx_group(event)
        if not group:
            continue
        for window in WINDOWS:
            if _in_window(event["effective_time"], t0, window):
                _inc(features, f"{group}_count_{window}d")
                features[f"{group}_any_{window}d"] = 1
        if _in_window(event["effective_time"], t0, 365):
            active_months.setdefault(group, set()).add(event["effective_time"].strftime("%Y-%m"))
            last_seen[group] = max(last_seen.get(group, event["effective_time"]), event["effective_time"])

    for group, months in active_months.items():
        _inc(features, f"{group}_active_months_365d", len(months))
    for group, event_time in last_seen.items():
        days = max(0.0, (t0 - event_time).total_seconds() / 86400.0)
        current = _num(features.get(f"{group}_days_since_last_365d"))
        _set_number(features, f"{group}_days_since_last_365d", days if current is None else min(current, days))


def _lab_group(code: str | None) -> str | None:
    return LAB_GROUP_ALIASES.get(_norm_code(code))


def _overlay_labs(features: dict[str, Any], events: list[dict[str, Any]], t0: datetime) -> None:
    by_group: dict[str, list[dict[str, Any]]] = {}
    for event in events:
        if event["event_type"] != "LAB" or event.get("value_num") is None:
            continue
        group = _lab_group(event.get("code"))
        if group:
            by_group.setdefault(group, []).append(event)

    for group, group_events in by_group.items():
        previous_last_365 = _num(features.get(f"lab_{group}_last_365d"))
        for window in WINDOWS:
            values = [event for event in group_events if _in_window(event["effective_time"], t0, window)]
            if values:
                _update_lab_window(features, group, window, values)
        values_365 = [event for event in group_events if _in_window(event["effective_time"], t0, 365)]
        if values_365:
            _update_lab_recency(features, group, values_365, t0, previous_last_365)
            _update_lab_flags(features, group, values_365)


def _update_lab_window(features: dict[str, Any], group: str, window: int, events: list[dict[str, Any]]) -> None:
    values = [float(event["value_num"]) for event in events]
    base_n = _int(features.get(f"lab_{group}_n_{window}d"))
    base_mean = _num(features.get(f"lab_{group}_mean_{window}d"))
    base_std = _num(features.get(f"lab_{group}_std_{window}d")) or 0.0
    base_min = _num(features.get(f"lab_{group}_min_{window}d"))
    base_max = _num(features.get(f"lab_{group}_max_{window}d"))
    base_sum = (base_mean or 0.0) * base_n
    base_s2 = ((base_std**2) + ((base_mean or 0.0) ** 2)) * base_n
    total_n = base_n + len(values)
    total_sum = base_sum + sum(values)
    total_s2 = base_s2 + sum(value * value for value in values)
    mean = total_sum / total_n
    variance = max(0.0, (total_s2 / total_n) - (mean * mean))

    _set_number(features, f"lab_{group}_n_{window}d", total_n)
    _set_number(features, f"lab_{group}_last_{window}d", values[-1])
    _set_number(features, f"lab_{group}_mean_{window}d", mean)
    _set_number(features, f"lab_{group}_min_{window}d", min([value for value in [base_min, *values] if value is not None]))
    _set_number(features, f"lab_{group}_max_{window}d", max([value for value in [base_max, *values] if value is not None]))
    _set_number(features, f"lab_{group}_std_{window}d", variance**0.5)


def _update_lab_recency(
    features: dict[str, Any],
    group: str,
    events: list[dict[str, Any]],
    t0: datetime,
    previous_last_365: float | None,
) -> None:
    ordered = sorted(events, key=lambda event: event["effective_time"])
    last = ordered[-1]
    last_value = float(last["value_num"])
    days = max(0.0, (t0 - last["effective_time"]).total_seconds() / 86400.0)
    _set_number(features, f"lab_{group}_days_since_last_365d", days)

    if len(ordered) >= 2:
        previous_value = float(ordered[-2]["value_num"])
    else:
        previous_value = previous_last_365
    if previous_value is not None:
        _set_number(features, f"lab_{group}_delta_last_prev_365d", last_value - previous_value)
    if len(ordered) >= 2:
        first = ordered[0]
        span_days = max(0.0, (last["effective_time"] - first["effective_time"]).total_seconds() / 86400.0)
        if span_days > 0:
            _set_number(features, f"lab_{group}_slope_per_day_365d", (last_value - float(first["value_num"])) / span_days)


def _update_lab_flags(features: dict[str, Any], group: str, events: list[dict[str, Any]]) -> None:
    for flag_name, flag_group, predicate in LAB_FLAG_RULES:
        if flag_group != group:
            continue
        flags = [predicate(float(event["value_num"]), event.get("unit") or "") for event in events]
        flags = [flag for flag in flags if flag is not None]
        if not flags:
            continue
        features[f"lab_{flag_name}_any_365d"] = int(bool(_int(features.get(f"lab_{flag_name}_any_365d")) or any(flags)))
        features[f"lab_{flag_name}_last_365d"] = int(bool(flags[-1]))


def _ft4_low(value: float, unit: str) -> bool | None:
    normalized = _norm_code(unit)
    if "PMOL" in normalized:
        return value < 12.0
    if "NG/DL" in normalized:
        return value < 0.8
    return None


def _ft4_high(value: float, unit: str) -> bool | None:
    normalized = _norm_code(unit)
    if "PMOL" in normalized:
        return value > 22.0
    if "NG/DL" in normalized:
        return value > 1.8
    return None


LAB_FLAG_RULES = [
    ("HGB_low_lt12", "HGB", lambda value, unit: value < 12.0),
    ("HGB_low_lt13", "HGB", lambda value, unit: value < 13.0),
    ("MCV_low_lt80", "MCV", lambda value, unit: value < 80.0),
    ("RDW_high_gt14_5", "RDW_CV", lambda value, unit: value > 14.5),
    ("FERRITIN_low_lt30", "FERRITIN", lambda value, unit: value < 30.0),
    ("IRON_low_lt60", "IRON", lambda value, unit: value < 60.0),
    ("TSH_low_lt0_4", "TSH", lambda value, unit: value < 0.4),
    ("TSH_high_gt4", "TSH", lambda value, unit: value > 4.0),
    ("TSH_high_gt10", "TSH", lambda value, unit: value > 10.0),
    ("FT4_low", "FT4", _ft4_low),
    ("FT4_high", "FT4", _ft4_high),
    ("EGFR_low_lt60", "EGFR", lambda value, unit: value < 60.0),
    ("LDL_high_ge130", "CHOL_LDL", lambda value, unit: value >= 130.0),
    ("TG_high_ge150", "TRIGLYCERIDE", lambda value, unit: value >= 150.0),
    ("CHOL_high_ge200", "CHOL_TOTAL", lambda value, unit: value >= 200.0),
    ("GLU_FASTING_high_ge100", "GLU_FASTING", lambda value, unit: value >= 100.0),
    ("GLU_FASTING_diabetes_ge126", "GLU_FASTING", lambda value, unit: value >= 126.0),
]
