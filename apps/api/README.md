# Klinik Risk Asistanı API

FastAPI tabanlı MVP servisidir.

## Çalıştırma

```powershell
pip install -r apps/api/requirements.txt
$env:DATABASE_URL="postgresql://postgres:PAROLA@localhost:5432/clinical_assistant"
uvicorn apps.api.app.main:app --reload --port 8000
```

veya proje kökünde:

```powershell
docker compose up --build api
```

## Kapsam

- `POST /auth/login`
- `GET /patients`
- `GET /patients/{patient_id}/summary`
- `GET /patients/{patient_id}/timeline`
- `POST /patients/{patient_id}/events`
- `POST /patients/{patient_id}/recompute-features`
- `POST /predictions/run`
- `POST /patients/{patient_id}/assistant/chat`
- `GET /admin/users`
- `GET /admin/model-versions`
- `GET /admin/risk-thresholds`
- `GET /admin/audit-logs`

`DATABASE_URL` verildiğinde endpointler PostgreSQL'den okur/yazar. Bu değişken
verilmezse API demo store ile çalışır.

PostgreSQL şeması `migrations/001_initial.sql` içindedir; büyük veri importu
için `scripts/import_features.py` başlangıç scripti eklendi.

## Kullanıcı ve rol yönetimi

Login artık yalnızca `users` tablosunda aktif kayıt varsa çalışır. Rol frontend
tarafında değiştirilemez; API giriş yapan kullanıcının `doctor` veya `admin`
rolünü veritabanından döndürür.

Doktor kullanıcısı oluşturma:

```powershell
$env:DATABASE_URL="postgresql://postgres:PAROLA@localhost:5432/clinical_assistant"
python apps/api/scripts/create_user.py --email doctor@example.edu --role doctor
```

Admin kullanıcısı oluşturma:

```powershell
$env:DATABASE_URL="postgresql://postgres:PAROLA@localhost:5432/clinical_assistant"
python apps/api/scripts/create_user.py --email admin@example.edu --role admin
```

Güvenlik notları:

- Parolalar düz metin tutulmaz; `PBKDF2-SHA256` hash olarak saklanır.
- Login sorguları parametreli `psycopg` sorgularıyla çalışır; kullanıcı girdisi
  SQL stringine birleştirilmez.
- Pasif kullanıcılar giriş yapamaz.

Not: Şu an tam feature recompute eğitimdeki tüm `extract_features.py`
mantığını yeniden çalıştırmaz; manuel event sonrası ilgili hastayı `stale`
yapar, recompute çağrısında stale bayrağını temizleyip demo amaçlı
`manual_event_count_365d` alanını günceller. Tam klinik recompute sonraki
entegrasyon adımıdır.
