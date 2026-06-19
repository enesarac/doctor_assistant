from fastapi import APIRouter

from ..data_source import get_store
from ..schemas import AuditLogOut, UserOut
from ..services.model_service import model_service

router = APIRouter(prefix="/admin", tags=["admin"])


@router.get("/users", response_model=list[UserOut])
def users() -> list[UserOut]:
    return get_store().list_users()


@router.get("/model-versions")
def model_versions() -> dict:
    return {
        "active_model": "clinical_xgb_v1",
        "artifact_dir": str(model_service.artifact_dir),
        "metrics": model_service.model_card.get("labels", {}),
    }


@router.get("/risk-thresholds")
def risk_thresholds() -> dict:
    return model_service.thresholds


@router.get("/audit-logs", response_model=list[AuditLogOut])
def audit_logs() -> list[AuditLogOut]:
    return get_store().list_audit_logs()
