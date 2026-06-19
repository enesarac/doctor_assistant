from fastapi import APIRouter, HTTPException

from ..constants import MODEL_VERSION
from ..data_source import get_store
from ..schemas import PredictionRunRequest, PredictionRunResponse
from ..services.model_service import model_service

router = APIRouter(prefix="/predictions", tags=["predictions"])


@router.post("/run", response_model=PredictionRunResponse)
def run_prediction(payload: PredictionRunRequest) -> PredictionRunResponse:
    store = get_store()
    try:
        feature = store.latest_feature(payload.patient_id)
    except KeyError:
        raise HTTPException(status_code=404, detail="Hasta feature kaydı bulunamadı") from None

    if payload.t0 is not None and payload.t0 != feature.t0:
        raise HTTPException(status_code=404, detail="Seçilen t0 için feature kaydı bulunamadı")

    response = PredictionRunResponse(
        patient_id=payload.patient_id,
        t0=feature.t0,
        model_version=MODEL_VERSION,
        risks=model_service.predict_all(feature.features_json),
    )
    store.add_prediction(response)
    return response
