from fastapi import APIRouter, HTTPException, Path, Query

from ..data_source import get_store
from ..schemas import ClinicalSummary, EventCreate, EventOut, FeatureOut, PatientPage, PatientSearchItem, PatientStats, PatientSummary, PredictionHistoryItem

router = APIRouter(prefix="/patients", tags=["patients"])


@router.get("", response_model=list[PatientSearchItem])
def search_patients(query: str | None = Query(default=None, max_length=64)) -> list[PatientSearchItem]:
    store = get_store()
    rows = []
    for patient in store.search_patients(query):
        is_stale = patient["is_stale"] if "is_stale" in patient else store.latest_feature(patient["patient_id"]).is_stale
        rows.append(
            PatientSearchItem(
                patient_id=patient["patient_id"],
                display_label=patient.get("display_label"),
                last_seen_at=patient.get("last_seen_at"),
                age_years=patient.get("age_years"),
                blood_type=patient.get("blood_type"),
                is_stale=is_stale,
            )
        )
    return rows


@router.get("/page", response_model=PatientPage)
def patient_page(
    query: str | None = Query(default=None, max_length=64),
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
) -> PatientPage:
    store = get_store()
    rows = []
    for patient in store.search_patients(query, limit=limit, offset=offset):
        is_stale = patient["is_stale"] if "is_stale" in patient else store.latest_feature(patient["patient_id"]).is_stale
        rows.append(
            PatientSearchItem(
                patient_id=patient["patient_id"],
                display_label=patient.get("display_label"),
                last_seen_at=patient.get("last_seen_at"),
                age_years=patient.get("age_years"),
                blood_type=patient.get("blood_type"),
                is_stale=is_stale,
            )
        )
    return PatientPage(items=rows, total=store.count_patients(query), limit=limit, offset=offset)


@router.get("/stats/summary", response_model=PatientStats)
def patient_stats() -> PatientStats:
    return PatientStats(**get_store().patient_stats())


PATIENT_ID_PATH = Path(min_length=1, max_length=64, pattern=r"^[A-Za-z0-9_.-]+$")


@router.get("/{patient_id}/summary", response_model=PatientSummary)
def patient_summary(patient_id: str = PATIENT_ID_PATH) -> PatientSummary:
    store = get_store()
    patient = store.get_patient(patient_id)
    if patient is None:
        raise HTTPException(status_code=404, detail="Hasta bulunamadı")
    try:
        feature = store.latest_feature(patient_id)
    except KeyError:
        raise HTTPException(status_code=404, detail="Hasta feature kaydı bulunamadı") from None
    latest = store.patient_predictions(patient_id)[-3:]
    return PatientSummary(
        patient_id=patient_id,
        display_label=patient.get("display_label"),
        selected_t0=feature.t0,
        last_seen_at=patient["last_seen_at"],
        age_years=patient.get("age_years"),
        blood_type=patient.get("blood_type"),
        is_stale=feature.is_stale,
        latest_predictions=[item.model_dump(mode="json") for item in latest],
    )


@router.get("/{patient_id}/timeline", response_model=list[EventOut])
def patient_timeline(patient_id: str = PATIENT_ID_PATH, limit: int = Query(default=50, ge=1, le=500)) -> list[EventOut]:
    return get_store().patient_events(patient_id, limit=limit)


@router.get("/{patient_id}/clinical-summary", response_model=ClinicalSummary)
def patient_clinical_summary(patient_id: str = PATIENT_ID_PATH) -> ClinicalSummary:
    try:
        return get_store().clinical_summary(patient_id)
    except KeyError:
        raise HTTPException(status_code=404, detail="Hasta klinik özeti bulunamadı") from None


@router.get("/{patient_id}/features", response_model=FeatureOut)
def patient_features(patient_id: str = PATIENT_ID_PATH) -> FeatureOut:
    try:
        return get_store().latest_feature(patient_id)
    except KeyError:
        raise HTTPException(status_code=404, detail="Hasta feature kaydı bulunamadı") from None


@router.post("/{patient_id}/events", response_model=EventOut)
def add_patient_event(patient_id: str = PATIENT_ID_PATH, payload: EventCreate = ...) -> EventOut:
    store = get_store()
    if store.get_patient(patient_id) is None:
        raise HTTPException(status_code=404, detail="Hasta bulunamadı")
    return store.add_event(patient_id, payload)


@router.post("/{patient_id}/recompute-features", response_model=FeatureOut)
def recompute_features(patient_id: str = PATIENT_ID_PATH) -> FeatureOut:
    try:
        return get_store().recompute_features(patient_id)
    except KeyError:
        raise HTTPException(status_code=404, detail="Hasta feature kaydı bulunamadı") from None


@router.get("/{patient_id}/predictions", response_model=list[PredictionHistoryItem])
def patient_predictions(patient_id: str = PATIENT_ID_PATH) -> list[PredictionHistoryItem]:
    return get_store().patient_predictions(patient_id)
