from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from .routers import admin, assistant, auth, patients, predictions

app = FastAPI(title="Klinik Risk Asistanı API", version="0.1.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000", "http://127.0.0.1:3000"],
    allow_origin_regex=r"http://(localhost|127\.0\.0\.1):\d+",
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth.router)
app.include_router(patients.router)
app.include_router(assistant.router)
app.include_router(predictions.router)
app.include_router(admin.router)


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}
