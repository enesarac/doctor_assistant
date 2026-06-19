@echo off
cd /d C:\Users\esara\Downloads\bitirme_1
if "%DATABASE_URL%"=="" (
  echo DATABASE_URL is not set.
  echo Example: set DATABASE_URL=postgresql://postgres:YOUR_PASSWORD@localhost:5432/clinical_assistant
  pause
  exit /b 1
)
.\.venv\Scripts\python.exe -m uvicorn apps.api.app.main:app --host 127.0.0.1 --port 8000
pause
