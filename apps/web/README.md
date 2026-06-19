# Klinik Risk Asistanı Web

Next.js tabanlı doktor/admin arayüzü.

## Çalıştırma

```powershell
cd apps/web
npm install
$env:NEXT_PUBLIC_API_BASE_URL="http://127.0.0.1:8000"
npm run dev
```

Adres:

```text
http://localhost:3000
```

## MVP ekranları

- Login
- Doktor dashboard
- Hasta detay
- Manuel `DX/LAB/RX` event modalı
- Admin dashboard

Rol değişimi kullanıcı arayüzünden yapılamaz. Giriş başarılı olunca rol API'den
gelir:

- `doctor` rolü: doktor ekranları.
- `admin` rolü: doktor ekranları + yönetim ekranı.

## API bağlantısı

Web arayüzü artık statik veri yerine FastAPI endpointlerini kullanır:

- `POST /auth/login`
- `GET /patients?query=...`
- `GET /patients/{patient_id}/summary`
- `GET /patients/{patient_id}/timeline`
- `POST /predictions/run`
- `POST /patients/{patient_id}/events`
- `POST /patients/{patient_id}/recompute-features`
- `GET /admin/users`
- `GET /admin/model-versions`
- `GET /admin/risk-thresholds`
- `GET /admin/audit-logs`

Bu yüzden web'i açmadan önce API çalışmalı:

```powershell
cd C:\Users\esara\Downloads\bitirme_1
$env:DATABASE_URL="postgresql://postgres:YOUR_PASSWORD@localhost:5432/clinical_assistant"
uvicorn apps.api.app.main:app --reload --port 8000
```

Eski prototipteki ayrı `Predictions`, `Settings`, `Users`, `Audit Logs`,
`Model Versions` ekranları kaldırıldı; bu işlevler planla uyumlu ana doktor ve
admin ekranlarına toplandı.
