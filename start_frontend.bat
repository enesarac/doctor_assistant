@echo off
cd /d C:\Users\esara\Downloads\bitirme_1\apps\web
set NEXT_PUBLIC_API_BASE_URL=http://127.0.0.1:8000
set NEXT_TELEMETRY_DISABLED=1
set NODE_OPTIONS=--max-old-space-size=4096
"C:\Program Files\nodejs\node.exe" ".\node_modules\next\dist\bin\next" dev --turbo -H 127.0.0.1 -p 3000
pause
