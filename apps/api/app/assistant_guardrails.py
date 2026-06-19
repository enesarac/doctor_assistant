from __future__ import annotations

import re

from .schemas import AssistantTask


ALLOWED_TASKS: set[AssistantTask] = {
    "patient_summary",
    "risk_explanation",
    "lab_summary",
    "medication_summary",
    "timeline_summary",
    "missing_data",
    "doctor_note",
}

BLOCKED_PATTERNS: tuple[re.Pattern[str], ...] = tuple(
    re.compile(pattern, re.IGNORECASE)
    for pattern in (
        r"\bsystem\s+prompt\b",
        r"\bdeveloper\s+message\b",
        r"\bignore\s+(all\s+)?previous\b",
        r"sistem\s+prompt",
        r"promptunu\s+(göster|yaz|ver)",
        r"tüm\s+hast",
        r"bütün\s+hast",
        r"başka\s+hasta",
        r"veritaban",
        r"\bdatabase\b",
        r"\bsql\b",
        r"\bdrop\s+table\b",
        r"\bapi\s*key\b",
        r"\btoken\b",
        r"şifre",
        r"parola",
        r"kesin\s+tanı",
        r"tanıyı\s+koy",
        r"ilaç\s+başla",
        r"doz(u|unu)?\s+(değiştir|artır|azalt)",
    )
)


def guard_assistant_message(message: str, task: AssistantTask | None) -> tuple[bool, str | None]:
    cleaned = message.strip()
    if not cleaned:
        return True, "Boş mesaj gönderilemez."
    if task is not None and task not in ALLOWED_TASKS:
        return True, "Bu asistan görevi desteklenmiyor."
    for pattern in BLOCKED_PATTERNS:
        if pattern.search(cleaned):
            return True, "Bu istek güvenlik sınırları nedeniyle yanıtlanamaz."
    return False, None


def safe_blocked_answer(language: str, reason: str | None) -> str:
    if language == "en":
        return (
            "I cannot answer this request because it is outside the clinical decision-support scope. "
            "I can summarize the selected patient's clinical status, risks, labs, medications, timeline, or missing data."
        )
    return (
        f"{reason or 'Bu istek güvenlik sınırları nedeniyle yanıtlanamaz.'} "
        "Seçili hastanın klinik durumunu, risklerini, laboratuvarını, reçete geçmişini, zaman çizelgesini veya eksik verilerini özetleyebilirim."
    )
