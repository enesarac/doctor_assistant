from __future__ import annotations

from .schemas import ClinicalSummary, EventOut, PatientSummary, PredictionHistoryItem


def build_patient_context(
    summary: PatientSummary,
    clinical_summary: ClinicalSummary,
    predictions: list[PredictionHistoryItem],
    timeline: list[EventOut],
    language: str,
) -> tuple[str, list[str]]:
    sources = ["patient_summary", "clinical_summary"]
    lines: list[str] = [
        "SELECTED PATIENT CONTEXT",
        f"patient_id: {summary.patient_id}",
        f"age_years: {summary.age_years if summary.age_years is not None else 'unknown'}",
        f"blood_type: {summary.blood_type or 'unknown'}",
        f"last_seen_at: {summary.last_seen_at.isoformat()}",
        f"selected_t0: {summary.selected_t0.isoformat()}",
        f"data_status: {'stale' if summary.is_stale else 'current'}",
        f"clinical_summary_source: {clinical_summary.data_quality}",
        "",
        "DIAGNOSIS SUMMARY",
        *_format_items(clinical_summary.diagnosis_summary, language),
        "",
        "LAB SUMMARY",
        *_format_items(clinical_summary.lab_summary, language),
        "",
        "MEDICATION SUMMARY",
        *_format_items(clinical_summary.medication_summary, language),
        "",
        "ATTENTION ITEMS",
        *_format_items(clinical_summary.attention_items, language),
    ]
    if predictions:
        sources.append("predictions")
        lines.extend(["", "LATEST RISK PREDICTIONS"])
        for item in predictions[:9]:
            lines.append(
                f"- {item.label}: calibrated_risk={item.calibrated_risk:.4f}, "
                f"band={item.risk_band}, model={item.model_version}, at={item.created_at.isoformat()}"
            )
    if timeline:
        sources.append("timeline")
        lines.extend(["", "RECENT TIMELINE EVENTS"])
        for event in timeline[:12]:
            value = event.value_text or event.value_num
            unit = f" {event.unit}" if event.unit else ""
            lines.append(f"- {event.event_time.isoformat()} | {event.event_type} | {event.code} | {value or '-'}{unit}")
    return "\n".join(lines), sources


def _format_items(items: list, language: str) -> list[str]:
    if not items:
        return ["- no data"]
    formatted: list[str] = []
    for item in items[:12]:
        label = item.label_en if language == "en" else item.label_tr
        detail = item.detail_en if language == "en" else item.detail_tr
        value = item.value
        if value is None or value == "":
            value_text = detail or "no data"
        elif isinstance(value, bool):
            value_text = "yes" if value else "no"
        else:
            value_text = str(value)
        if item.unit:
            value_text = f"{value_text} {item.unit}"
        if detail and detail != value_text:
            value_text = f"{value_text} ({detail})"
        formatted.append(f"- {label}: {value_text}; status={item.status}")
    return formatted
