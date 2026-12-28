# Klinik Risk Asistanı

Anonimleştirilmiş hasta kayıtlarından üç hastalık için **365 günlük risk tahmini** yapan ve sonucu doktora açıklayarak sunan uçtan uca web uygulaması. Bilgisayar Mühendisliği bitirme projesi, 2026.

Proje ham veriden arayüze kadar bütün adımları kapsar: veri hazırlama, model eğitimi, kalibrasyon, API, veritabanı, doktor ekranı ve hasta özetini anlatan bir dil modeli asistanı.

> Bu bir karar destek prototipidir. Tanı koymaz ve klinik kullanım için doğrulanmamıştır.

**Teknolojiler:** Python, XGBoost, scikit-learn, SHAP, FastAPI, PostgreSQL, Next.js, TypeScript, vLLM (Qwen3-8B), Docker Compose

## Neler yapıyor?

- **Risk tahmini:** Hipertansiyon, demir eksikliği anemisi ve hipotiroidi için kalibre edilmiş risk yüzdesi ve risk bandı gösterir.
- **Açıklama:** Her tahminde sonucu en çok etkileyen sinyalleri SHAP ile listeler.
- **Hasta geçmişi:** Tanı, laboratuvar ve reçete kayıtlarını tek zaman çizelgesinde birleştirir. Doktor yeni kayıt ekleyip tahmini yenileyebilir.
- **Klinik asistan:** Seçili hastanın özetini, laboratuvar sonuçlarını ve risk açıklamasını doğal dille anlatır. Kesin tanı, ilaç başlatma, doz değiştirme ve başka hastaya erişim isteklerini engelleyen kurallar içerir.
- **Yönetim:** Doktor ve admin rolleri, tahmin geçmişi ve işlem kaydı (audit log) bulunur.

## Veri ve model

| | |
|---|---|
| Ham veri | 5.888.069 satır, 210.314 anonim hasta |
| Yöntem | Hedef başına ayrı XGBoost modeli |
| Özellikler | 30, 90, 180 ve 365 günlük pencereler, SHAP ile seçilen 150 özellik |
| Değerlendirme | Hasta bazlı çapraz doğrulama (StratifiedGroupKFold) |
| Kalibrasyon | Isotonic |

Aynı hastanın kayıtları eğitim ve test tarafına bölünmez. Özellikler yalnızca tahmin anından önceki kayıtlardan üretilir. Böylece veri sızıntısı önlenir.

| Hedef | ICD kodu | AUROC (ort. ± std) | PR-AUC (ort.) |
|---|---|---:|---:|
| Hipertansiyon | I10 | 0,748 ± 0,009 | 0,173 |
| Demir eksikliği anemisi | D50 | 0,723 ± 0,011 | 0,114 |
| Hipotiroidi | E03 | 0,717 ± 0,013 | 0,096 |

Pozitif örnek oranı %2 ile %4 arasında olduğu için accuracy yerine AUROC ve PR-AUC raporlanmıştır.

## Mimari

```mermaid
flowchart LR
    A["Ham CSV kayıtları"] --> B["Zaman çizelgesi<br/>tanı, laboratuvar, reçete"]
    B --> C["Özellik çıkarma"]
    C --> D["XGBoost<br/>SHAP + kalibrasyon"]
    D --> E["FastAPI"]
    F[("PostgreSQL")] <--> E
    G["vLLM, Qwen3-8B"] <--> E
    E <--> H["Next.js<br/>doktor ve admin ekranları"]
```

| Yol | İçerik |
|---|---|
| `build_events.py`, `build_visits_db.py`, `build_dx_visit_db.py` | Ham veriden zaman çizelgesi ve ziyaret veritabanı |
| `make_dataset.py`, `extract_features.py`, `join_dataset_features.py` | Eğitim seti ve özellikler |
| `train_baseline.py`, `hyperparam_search_xgb.py`, `clinical_model_workflow.py` | Model eğitimi ve özellik seçimi |
| `calibrate_clinical_models.py` | Final model ve kalibrasyon |
| `apps/api` | FastAPI servisi, asistan ve PostgreSQL şeması |
| `apps/web` | Next.js arayüzü |

## Demo modunda çalıştırma

Hasta verisi ve eğitilmiş modeller gizlilik nedeniyle depoda yoktur. `DATABASE_URL` tanımlı değilse API yapay demo hastalarıyla ve demo tahminlerle açılır.

API (proje kök dizininde):

```powershell
pip install -r apps/api/requirements.txt
uvicorn apps.api.app.main:app --port 8000
```

Arayüz (ikinci bir terminalde):

```powershell
cd apps/web
npm install
$env:NEXT_PUBLIC_API_BASE_URL="http://127.0.0.1:8000"
npm run dev
```

Adres `http://localhost:3000`, demo hesabı `doctor@example.edu`, parola `demo`.

Klinik asistanın dil modeli yanıtları için `.env.example` içindeki `LLM_*` ayarları gerekir. Ayrıntılar: [apps/api/RUNPOD_LLM.md](apps/api/RUNPOD_LLM.md)

## PostgreSQL ile çalıştırma

```powershell
$env:DATABASE_URL="postgresql://postgres:YOUR_PASSWORD@localhost:5432/clinical_assistant"
uvicorn apps.api.app.main:app --port 8000
```

Tablo şeması `apps/api/migrations` klasöründedir. Hazır özellikler şu komutla aktarılır:

```powershell
python apps/api/scripts/import_features.py --train-csv train_full_r2_visit_dx_mt0_clinical_365d.csv --limit 1000
```

`docker-compose.yml` dosyası `postgres`, `api` ve `web` servislerini tanımlar.

## Sınırlılıklar

- Modeller tek bir veri kaynağıyla eğitildi, başka bir kurumun verisiyle sınanmadı.
- SHAP bir sinyalin tahmine etkisini gösterir, neden sonuç ilişkisi göstermez.
- Klinik kullanımdan önce dış doğrulama ve uzman değerlendirmesi gerekir.

## Ek araç: tanı kodu sayımı

`tani_kodu_sayim.py`, her tanı kodunun kaç farklı hastada geçtiğini sayar. Aynı hastada tekrar eden kod bir kez sayılır. Sonuç `tani_kodu_sayim_hasta_bazinda.csv` dosyasına yazılır.

## In English

End-to-end clinical decision support prototype (graduation project, 2026). It predicts 365-day risk for hypertension, iron deficiency anemia and hypothyroidism from about 5.9 million anonymized records of 210,000 patients. XGBoost models reach 0.72 to 0.75 AUROC with patient-level cross-validation, and SHAP explains each prediction. The system includes a FastAPI and PostgreSQL backend, a Next.js interface for doctors, and an LLM assistant (Qwen3-8B on vLLM) with safety rules.
