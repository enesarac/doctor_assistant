from fastapi import APIRouter, Path

from ..assistant_service import answer_patient_question
from ..schemas import AssistantChatRequest, AssistantChatResponse

router = APIRouter(prefix="/patients", tags=["assistant"])

PATIENT_ID_PATH = Path(min_length=1, max_length=64, pattern=r"^[A-Za-z0-9_.-]+$")


@router.post("/{patient_id}/assistant/chat", response_model=AssistantChatResponse)
def patient_assistant_chat(payload: AssistantChatRequest, patient_id: str = PATIENT_ID_PATH) -> AssistantChatResponse:
    return answer_patient_question(patient_id, payload)
