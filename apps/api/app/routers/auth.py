from time import monotonic

from fastapi import APIRouter, HTTPException
from starlette.responses import Response

from ..data_source import get_store
from ..schemas import LoginRequest, LoginResponse

router = APIRouter(prefix="/auth", tags=["auth"])

MAX_FAILED_ATTEMPTS = 5
COOLDOWN_SECONDS = 60
_login_attempts: dict[str, dict[str, float]] = {}


def _attempt_key(email: str) -> str:
    return email.strip().lower()


def _remaining_cooldown(key: str) -> int:
    state = _login_attempts.get(key)
    if not state:
        return 0
    locked_until = state.get("locked_until", 0.0)
    remaining = int(locked_until - monotonic())
    if remaining <= 0 and locked_until:
        _login_attempts.pop(key, None)
        return 0
    return max(remaining, 0)


def _record_failed_login(key: str) -> int:
    state = _login_attempts.setdefault(key, {"failed": 0.0, "locked_until": 0.0})
    state["failed"] += 1
    if state["failed"] >= MAX_FAILED_ATTEMPTS:
        state["locked_until"] = monotonic() + COOLDOWN_SECONDS
        state["failed"] = 0.0
        return COOLDOWN_SECONDS
    return 0


def _clear_login_attempts(key: str) -> None:
    _login_attempts.pop(key, None)


@router.post("/login", response_model=LoginResponse)
def login(payload: LoginRequest, response: Response) -> LoginResponse:
    key = _attempt_key(payload.email)
    remaining = _remaining_cooldown(key)
    if remaining:
        response.headers["Retry-After"] = str(remaining)
        raise HTTPException(
            status_code=429,
            headers={"Retry-After": str(remaining)},
            detail={
                "message": "Çok fazla hatalı giriş denemesi. Lütfen kısa süre sonra tekrar deneyin.",
                "retry_after": remaining,
            },
        )

    user = get_store().authenticate_user(payload.email, payload.password)
    if user is None:
        retry_after = _record_failed_login(key)
        if retry_after:
            response.headers["Retry-After"] = str(retry_after)
            raise HTTPException(
                status_code=429,
                headers={"Retry-After": str(retry_after)},
                detail={
                    "message": "Çok fazla hatalı giriş denemesi. Lütfen kısa süre sonra tekrar deneyin.",
                    "retry_after": retry_after,
                },
            )
        raise HTTPException(status_code=401, detail="Geçersiz kullanıcı veya parola")
    _clear_login_attempts(key)
    return LoginResponse(access_token=f"demo-{user.role}-token", role=user.role, email=user.email)


@router.get("/me")
def me() -> dict[str, str]:
    return {"email": "authenticated-user", "role": "doctor"}
