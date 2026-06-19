# Tanı Kodu Sayımı (Hasta Bazında Tekilleştirme)

Bu proje, `Check-Up - Data/Check_Up_Anadata` klasöründeki `Anadata_*.csv`
dosyalarını okuyup şu kural ile tanı kodlarını sayar:

- Aynı `HASTA_ID` için aynı `TANIKODU` kaç kez geçerse geçsin **1** sayılır.
- Aynı hastada farklı tanılar varsa, her biri ayrı ayrı sayılır.

Sonuç, tanı kodlarını **en çoktan en aza** sıralayarak
`tani_kodu_sayim_hasta_bazinda.csv` dosyasına yazar.

## Kurulum

```bash
pip install -r requirements.txt
```

## Çalıştırma

Proje kök dizininde:

```bash
python tani_kodu_sayim.py
```

## Çıktılar

- `tani_kodu_sayim_hasta_bazinda.csv`: `TANIKODU`, `HASTA_SAYISI`
- `tani_kodu_sayim_tmp.sqlite3`: işlem sırasında kullanılan geçici veritabanı

## Event tablosu (DX/LAB/RX birleştirme)

Bitirme projesi için veriyi modellemeye uygun hale getirmek adına;
tanı (DX), lab (LAB) ve reçete (RX) kayıtları tek bir zaman çizelgesi
(event timeline) tablosunda birleştirilebilir.

Başlangıç için önce küçük örnek veriyle (Ex - Data) çalıştır:

```bash
python build_events.py --dataset ex
```

Tam veri için:

```bash
python build_events.py --dataset full
```

Çıktı SQLite dosyası:
- `events_ex.sqlite3` veya `events_full.sqlite3`

## Doktor Asistanı MVP

Uçtan uca MVP iskeleti eklendi:

- `apps/api`: FastAPI servis katmanı.
- `apps/web`: Next.js doktor/admin arayüzü.
- `apps/api/migrations/001_initial.sql`: PostgreSQL tablo şeması.
- `docker-compose.yml`: `postgres`, `api`, `web` servisleri.
- `shared/clinical_targets.json`: ortak ICD hedefleri ve sabitler.

### Lokal demo

```powershell
docker compose up --build
```

Servisler:

- Web: `http://localhost:3000`
- API: `http://localhost:8000`
- API sağlık kontrolü: `http://localhost:8000/health`

### Hazır feature importu

PostgreSQL ayağa kalktıktan sonra örnek import:

```powershell
python apps/api/scripts/import_features.py --train-csv train_full_r2_visit_dx_mt0_clinical_365d.csv --limit 1000
```

Bu MVP klinik karar destek prototipidir; tanı koyan sistem olarak kullanılmaz.

### API'yi mevcut PostgreSQL'e bağlama

Docker kullanmadan lokal PostgreSQL'e bağlanmak için:

```powershell
cd C:\Users\esara\Downloads\bitirme_1
$env:DATABASE_URL="postgresql://postgres:PAROLA@localhost:5432/clinical_assistant"
uvicorn apps.api.app.main:app --reload --port 8000
```

`DATABASE_URL` tanımlıysa API gerçek PostgreSQL tablolarını kullanır. Tanımlı
değilse yalnızca demo verilerle çalışır.

