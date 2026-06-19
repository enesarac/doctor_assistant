# Klinik Risk Asistanı - Bitirme Projesi Sunum Notları

Bu dosya, bitirme projesi sunumunda hocalara teknik ve anlaşılır şekilde anlatım yapabilmek için hazırlanmıştır. İçerik slayt akışı, konuşmacı notları, teknik detaylar, veritabanı ilişkileri, model deneyleri, başarı/başarısızlık analizi ve demo akışını içerir.

## 1. Sunumun Ana Mesajı

Bu proje, anonimleştirilmiş hasta verilerinden yola çıkarak doktorlara üç klinik hedef için 365 günlük risk tahmini sunan uçtan uca bir klinik karar destek prototipidir.

Tahmin edilen ICD hedefleri:

| ICD | Hastalık / Klinik Hedef | Modelin Cevapladığı Soru |
|---|---|---|
| `I10` | Hipertansiyon | Bu hastada sonraki 365 gün içinde hipertansiyon tanısı görülme riski nedir? |
| `D50` | Demir eksikliği anemisi | Bu hastada sonraki 365 gün içinde demir eksikliği anemisi tanısı görülme riski nedir? |
| `E03` | Hipotiroidi | Bu hastada sonraki 365 gün içinde hipotiroidi tanısı görülme riski nedir? |

Sunumda vurgulanacak ana cümle:

> Bu sistem tanı koyan bir yapay zeka değil; doktorun hastanın geçmiş tanı, laboratuvar ve reçete verilerini hızlı incelemesine ve risk sinyallerini görmesine yardımcı olan açıklanabilir bir karar destek prototipidir.

## 2. Önerilen Sunum Akışı

Yaklaşık 20-25 dakikalık teknik sunum için önerilen slayt yapısı:

| Slayt | Başlık | Amaç |
|---:|---|---|
| 1 | Proje Başlığı ve Amaç | Projenin ne yaptığını tek cümlede anlat |
| 2 | Problem Tanımı | Sağlık verisinin karmaşıklığı ve doktor ihtiyacı |
| 3 | Veri Kaynakları | DX/LAB/RX ham veri yapısı |
| 4 | Hedef Değişkenler | I10, D50, E03 neden seçildi |
| 5 | Leakage ve `t0` Kavramı | Tahmin anı ve sızıntı kontrolü |
| 6 | Veri Pipeline | Ham veriden train dataset’e akış |
| 7 | Multiple `t0` Tasarımı | Hasta başına çoklu ziyaret mantığı |
| 8 | Feature Engineering | Klinik feature grupları |
| 9 | Modelleme Yaklaşımı | XGBoost ve neden seçildiği |
| 10 | Cross Validation | StratifiedGroupKFold ve hasta bazlı ayırma |
| 11 | Deney Sonuçları | Baseline ve iyileştirme metrikleri |
| 12 | SHAP Açıklanabilirlik | Doktor ekranındaki sinyaller |
| 13 | Kalibrasyon | Yüzde riskin anlamı |
| 14 | Sistem Mimarisi | Frontend, backend, database, model servis |
| 15 | Veritabanı Tasarımı | Tablolar ve ilişkiler |
| 16 | API Tasarımı | Ana endpointler |
| 17 | Arayüz / Demo | Doktor kullanım senaryosu |
| 18 | Güvenlik ve Etik | Anonim veri, audit log, karar destek dili |
| 19 | Sınırlılıklar | Klinik validasyon ve veri kısıtları |
| 20 | Gelecek Çalışmalar | LLM asistan, dış validasyon, üretim güvenliği |

## 3. Slayt Slayt Detaylı Anlatım

### Slayt 1 - Proje Başlığı

Başlık:

> Klinik Risk Asistanı: Anonim Hasta Verileriyle Açıklanabilir 365 Günlük Risk Tahmini

Konuşma:

> Bu projede anonimleştirilmiş hasta sağlık kayıtlarını kullanarak doktorlara karar destek sağlayan bir web tabanlı sistem geliştirdim. Sistem, hastanın geçmiş tanı, laboratuvar ve reçete kayıtlarını kullanarak üç ICD hedefi için 365 günlük risk tahmini üretmektedir. Modelin çıktısı kesin tanı değildir; doktorun dikkatini çekebilecek risk sinyallerini ve açıklanabilir tahminleri sunar.

Vurgulanacak noktalar:

- Uçtan uca sistem var.
- Sadece model değil, backend + frontend + PostgreSQL + tahmin geçmişi + klinik özet de var.
- Doktor kullanımına yönelik arayüz tasarlandı.

### Slayt 2 - Problem Tanımı

Problem:

- Hasta verileri farklı kaynaklarda dağınıktır.
- Tanı, laboratuvar ve reçete kayıtları ayrı dosyalardadır.
- Doktorun her hastanın geçmişini hızlı ve bütüncül görmesi zordur.
- Makine öğrenmesi modeli, risk sinyallerini erken gösterebilir.

Konuşma:

> Sağlık verisinde temel problem verinin çok parçalı olmasıdır. Bir hastanın tanıları ayrı dosyada, laboratuvar sonuçları ayrı dosyada, reçete bilgileri ayrı dosyada bulunabilir. Bu proje önce bu kayıtları hasta bazında zaman çizelgesine dönüştürüp daha sonra tahmin yapılabilir hale getirmektedir.

### Slayt 3 - Veri Kaynakları

Kullanılan veri tipleri:

| Veri Tipi | Sistem İçindeki Event Tipi | Örnek |
|---|---|---|
| Tanı | `DX` | ICD kodu |
| Laboratuvar | `LAB` | Hemoglobin, TSH, eGFR |
| Reçete | `RX` | İlaç adı / reçete metni |

Doğrulanan veri büyüklüğü:

| Kaynak | Satır | Tekil Hasta |
|---|---:|---:|
| `Ex - Data/Ex_Anadata` | 31.926 | 390 |
| `Check-Up - Data/Check_Up_Anadata` | 5.888.069 | 210.314 |

Konuşma:

> İlk olarak küçük örnek veri üzerinde veri yapısını inceledim. Ancak 390 hasta model eğitimi için yeterli olmadığı için asıl çalışma büyük Check-Up veri seti üzerinden yürütüldü.

### Slayt 4 - Hedef Değişkenler

Seçilen hedefler:

- `I10`: Hipertansiyon
- `D50`: Demir eksikliği anemisi
- `E03`: Hipotiroidi

Neden bu hedefler:

- ICD kodlarıyla doğrudan takip edilebilir.
- Laboratuvar ve reçete verileriyle anlamlı klinik sinyalleri vardır.
- Doktor arayüzünde açıklanabilir kartlar üretmeye uygundur.

Konuşma:

> Hedef değişkenleri seçerken sadece sık görülmesine değil, modelin açıklayabileceği klinik sinyallerin varlığına da baktım. Örneğin D50 için hemoglobin, ferritin, MCV gibi laboratuvarlar; E03 için TSH ve FT4; I10 için böbrek fonksiyonları, kardiyometabolik göstergeler ve antihipertansif reçeteler anlamlı sinyaller sağlayabilir.

### Slayt 5 - Leakage ve `t0`

Tanımlar:

- `t0`: Tahmine başladığımız tarih.
- Feature window: `t0` öncesindeki veriler.
- Label window: `t0` sonrasındaki 365 gün.
- Leakage: `t0` sonrasındaki bilginin feature olarak modele girmesi.

Konuşma:

> Modelin gerçekçi olması için en önemli nokta leakage kontrolüdür. Eğer model, tahmin tarihinden sonra gerçekleşmiş tanı veya laboratuvar sonucunu eğitim sırasında görürse bu artık tahmin değil, sonucu kopyalamak olur. Bu nedenle tüm feature sorguları sadece t0 ve öncesine bakacak şekilde tasarlandı.

Görsel:

```text
t0'dan önceki 365 gün                  t0                  t0'dan sonraki 365 gün
|--------------------------------------|-------------------------------------------|
         Feature penceresi                              Label penceresi
```

### Slayt 6 - Veri Pipeline

Pipeline:

```mermaid
flowchart LR
    A["Ham CSV dosyaları"] --> B["DX/LAB/RX event timeline"]
    B --> C["t0 seçimi"]
    C --> D["Label üretimi"]
    D --> E["Feature extraction"]
    E --> F["Dataset + Feature join"]
    F --> G["XGBoost eğitimi"]
    G --> H["SHAP + Kalibrasyon"]
    H --> I["FastAPI model servisi"]
    I --> J["Doktor web arayüzü"]
```

Konuşma:

> Projede sadece model eğitimi yapılmadı. Ham veriden başlayarak zaman çizelgesi oluşturma, leakage kontrollü dataset üretimi, feature extraction, model eğitimi, açıklanabilirlik, kalibrasyon ve web arayüzüne kadar uçtan uca bir hat kuruldu.

### Slayt 7 - Multiple `t0` Tasarımı

Tek `t0` problemi:

- Her hasta için sadece bir örnek.
- Eğitim verisi daha az.
- Gerçek klinik senaryoda hasta farklı zamanlarda tekrar gelebilir.

Multiple `t0` çözümü:

- Hasta başına en fazla 3 uygun ziyaret `t0` yapılır.
- İki `t0` arasında en az 180 gün olur.
- Aynı hasta train/test karışmasın diye Group CV kullanılır.

Doğrulanan dataset:

| Dataset | Satır | Tekil Hasta |
|---|---:|---:|
| `dataset_full_r2_visit_dx_mt0.csv` | 122.176 | 66.708 |

Konuşma:

> Multiple t0, aynı hastayı kopyalamak değildir. Hastanın farklı zamanlardaki klinik durumlarını ayrı tahmin anları olarak kullanmaktır. Bu gerçek hayata daha yakındır çünkü doktor hastayı her gelişinde yeniden değerlendirir.

### Slayt 8 - Label Dağılımı

Multiple `t0` sonrası label dağılımı:

| Label | Kullanılabilir Satır | Pozitif | Negatif | Pozitif Oranı |
|---|---:|---:|---:|---:|
| `I10` | 106.617 | 4.484 | 102.133 | 4,21% |
| `D50` | 109.360 | 4.095 | 105.265 | 3,74% |
| `E03` | 110.912 | 2.555 | 108.357 | 2,30% |

Konuşma:

> Sınıflar oldukça dengesizdir. Bu nedenle sadece accuracy kullanmak yanıltıcı olurdu. AUROC ve PR-AUC raporladım. PR-AUC özellikle pozitif sınıfın az olduğu sağlık problemlerinde daha bilgilendiricidir.

### Slayt 9 - Feature Engineering

Feature grupları:

| Grup | Örnek Feature |
|---|---|
| Tanı sayımları | `dx_count_30d`, `dx_unique_365d` |
| ICD komorbidite | `comorb_anemia_any_365d` |
| Lab özetleri | `lab_HGB_min_365d`, `lab_TSH_max_365d` |
| Lab recency | `lab_EGFR_days_since_last_365d` |
| Lab trend | `lab_HGB_delta_last_prev_365d` |
| Klinik eşik | `lab_HGB_low_lt12_any_365d` |
| Reçete | `rx_antihypertensive_active_months_365d` |
| Missingness | `<feature>_is_missing` |

Feature pencereleri:

- 30 gün
- 90 gün
- 180 gün
- 365 gün

Konuşma:

> İlk feature seti daha çok sayım ağırlıklıydı. Sonra modeli klinik sinyale yaklaştırmak için lab trendleri, son ölçümden beri geçen süre, komorbidite grupları, reçete aktif ay sayısı ve klinik eşik flag’leri eklendi.

### Slayt 10 - Tech Stack

| Katman | Teknoloji | Neden |
|---|---|---|
| Model | XGBoost | Tabular sağlık verisinde güçlü, NaN yönetimi iyi, SHAP ile açıklanabilir |
| Veri işleme | Python | CSV/SQLite/feature pipeline için uygun |
| Ara veri | SQLite | Büyük ham event pipeline için pratik |
| API | FastAPI | Hızlı, tip destekli, Python model entegrasyonu kolay |
| Veritabanı | PostgreSQL | İlişkisel klinik kayıt, audit log ve prediction history için uygun |
| Frontend | Next.js + React + TypeScript | Modern web arayüzü, bileşen bazlı yapı |
| Açıklanabilirlik | SHAP | Hasta bazlı ve global feature etkisi |
| Kalibrasyon | Isotonic calibration | Yüzde riskin daha güvenilir sunulması |

Konuşma:

> XGBoost’u seçmemin nedeni, verinin tabular olması ve sağlık kayıtlarının eksik değer içermesidir. Derin öğrenme tabanlı bir model bu proje için maliyetli, daha zor açıklanabilir ve daha fazla optimizasyon gerektiren bir seçenekti. Bu yüzden önce güçlü ve açıklanabilir bir klasik ML hattı kurdum.

### Slayt 11 - Model Eğitimi ve CV

Kullanılan değerlendirme:

- 5-fold `StratifiedGroupKFold`
- `groups = patient_id`
- Her label ayrı eğitildi.
- Aynı hasta train ve test tarafında aynı anda bulunmadı.

Konuşma:

> Multiple t0 kullandığım için klasik satır bazlı cross-validation leakage oluşturabilirdi. Aynı hastanın bir ziyareti train’de, başka ziyareti test’te olursa model hasta profilini öğrenmiş olur. Bu yüzden Group CV kullandım.

Görsel:

```mermaid
flowchart TB
    A["Hasta ANON_001 - t0 #1"] --> G1["Fold A"]
    B["Hasta ANON_001 - t0 #2"] --> G1
    C["Hasta ANON_001 - t0 #3"] --> G1
    D["Hasta ANON_777 - t0 #1"] --> G2["Fold B"]
    E["Hasta ANON_777 - t0 #2"] --> G2
```

### Slayt 12 - Deney Sonuçları

Ana deneylerin AUROC karşılaştırması:

| Deney | I10 | D50 | E03 |
|---|---:|---:|---:|
| Tek `t0` + StratifiedKFold | 0,7267 | 0,7295 | 0,7109 |
| Multiple `t0` + Group CV | 0,7326 | 0,7075 | 0,6962 |
| NaN keep | 0,7345 | 0,7079 | 0,6953 |
| NaN keep + missing indicator | 0,7367 | 0,7079 | 0,6971 |
| Klinik full feature | 0,7463 | 0,7222 | 0,7170 |
| Klinik selected feature | 0,7479 | 0,7228 | 0,7169 |

Konuşma:

> İlk bakışta tek t0 bazı hedeflerde daha yüksek görünebilir. Ancak multiple t0 + Group CV daha gerçekçi ve daha zor bir değerlendirmedir. Klinik feature’lar eklendiğinde üç hedefte de anlamlı AUROC artışı elde edildi.

### Slayt 13 - Final Model Sonuçları

Final seçilen model:

- Multiple `t0`
- 30/90/180/365 feature pencereleri
- Klinik feature’lar
- Missing indicators
- XGBoost
- SHAP top 150 feature
- Isotonic calibration

Final CV sonuçları:

| Label | AUROC Mean | AUROC Std | PR-AUC Mean | PR-AUC Std |
|---|---:|---:|---:|---:|
| `I10` | 0,747868 | 0,009169 | 0,173266 | 0,013917 |
| `D50` | 0,722765 | 0,010608 | 0,113884 | 0,004637 |
| `E03` | 0,716850 | 0,013498 | 0,095816 | 0,006564 |

Konuşma:

> Bu değerler klinik üretim sistemi için yeterlidir demiyorum. Ancak bitirme projesi kapsamında, leakage kontrolü yapılmış, hasta bazlı CV ile değerlendirilmiş, açıklanabilir ve kalibre edilmiş bir risk tahmin prototipi için savunulabilir sonuçlardır.

### Slayt 14 - Kalibrasyon

Kalibrasyon neden gerekli:

- AUROC sıralama kalitesini ölçer.
- Doktor ekranında gösterilen `% risk` için skorun olasılık gibi yorumlanabilmesi gerekir.
- Bu nedenle isotonic calibration eklendi.

Kalibrasyon holdout sonuçları:

| Label | Calibrated AUROC | Calibrated PR-AUC | Brier | ECE |
|---|---:|---:|---:|---:|
| `I10` | 0,749838 | 0,166080 | 0,037364 | 0,000000003 |
| `D50` | 0,736576 | 0,117509 | 0,034488 | 0,000000002 |
| `E03` | 0,712352 | 0,082956 | 0,021746 | 0,000000479 |

Konuşma:

> Risk kartında gördüğümüz yüzde değerleri sadece ham model skoru değildir. XGBoost’un raw tahmini kalibratörden geçirilir. Böylece kullanıcıya daha yorumlanabilir bir risk yüzdesi sunulur.

### Slayt 15 - Risk Bandı Mantığı

Risk bandı eşikleri:

| Label | Düşük < | Orta Aralık | Yüksek >= |
|---|---:|---:|---:|
| `I10` | 3,19% | 3,19% - 7,65% | 7,65% |
| `D50` | 3,98% | 3,98% - 8,08% | 8,08% |
| `E03` | 2,29% | 2,29% - 4,45% | 4,45% |

Konuşma:

> Bu eşikler tıbbi tanı eşikleri değildir. Kalibrasyon setindeki göreli dağılıma göre belirlenmiştir. Örneğin E03 pozitif oranı düşük olduğu için yüzde 5 civarı bir risk, o hedef için yüksek risk grubuna denk gelebilir.

### Slayt 16 - SHAP Açıklanabilirlik

Ekranda gösterilen “risk sinyalleri”:

- Modelin kullandığı tüm feature’lar değildir.
- Seçili 150 feature içinden ilgili hasta için en yüksek mutlak SHAP katkısına sahip ilk 5 sinyaldir.

Örnek:

| Label | Örnek Sinyal |
|---|---|
| `I10` | eGFR, tanı sayısı, komorbidite toplamı |
| `D50` | anemi tanısı, hemoglobin minimumu, ferritin |
| `E03` | tiroid ilişkili tanı, TSH maksimumu, tiroid ilacı |

Konuşma:

> SHAP burada modelin neden böyle bir skor verdiğini açıklamamızı sağlar. Ancak SHAP nedensellik değildir. Bir feature’ın riski azaltıyor görünmesi, klinik olarak o özelliğin koruyucu olduğu anlamına gelmez; bu veri içindeki model davranışıdır.

### Slayt 17 - Sistem Mimarisi

```mermaid
flowchart LR
    U["Doktor / Admin"] --> W["Next.js Web UI"]
    W --> A["FastAPI Backend"]
    A --> P["PostgreSQL"]
    A --> M["XGBoost Model Artifacts"]
    A --> C["Clinical Summary Service"]
    A --> S["SHAP + Calibration"]
    P --> A
    M --> A
```

Katmanlar:

- Web UI: doktor ve admin ekranları.
- API: hasta, tahmin, event, auth, admin endpointleri.
- PostgreSQL: hasta, event, feature, tahmin geçmişi, audit log.
- Model artefact: XGBoost modelleri, kalibratörler, threshold JSON’ları.

Konuşma:

> Sistemi sadece notebook seviyesinde bırakmadım. Modeli backend servis olarak kullanan ve doktor arayüzünden dinamik tahmin çalıştırılabilen bir mimariye taşıdım.

### Slayt 18 - Veritabanı ER Diyagramı

```mermaid
erDiagram
    users ||--o{ predictions : creates
    users ||--o{ audit_logs : writes
    patients ||--o{ visits : has
    patients ||--o{ events : has
    patients ||--o{ patient_features : has
    patients ||--o{ predictions : has
    patients ||--o{ audit_logs : referenced_by

    users {
        bigint id PK
        text email
        text password_hash
        text role
        boolean is_active
        timestamptz created_at
    }

    patients {
        text patient_id PK
        timestamptz first_seen_at
        timestamptz last_seen_at
        smallint age_years
        text blood_type
        timestamptz demographics_observed_at
        text display_label
    }

    events {
        bigint id PK
        text patient_id FK
        timestamptz event_time
        text event_type
        text code
        double value_num
        text value_text
        text unit
        text source
    }

    patient_features {
        text patient_id FK
        timestamptz t0
        jsonb features_json
        text feature_version
        boolean is_stale
    }

    predictions {
        bigint id PK
        text patient_id FK
        timestamptz t0
        text label
        double raw_score
        double calibrated_risk
        text risk_band
        jsonb top_features_json
    }

    audit_logs {
        bigint id PK
        bigint actor_user_id FK
        text action
        text patient_id FK
        text entity_type
        jsonb before_json
        jsonb after_json
    }
```

Konuşma:

> PostgreSQL tarafında ilişkisel bir yapı kullandım. Hasta ana kayıtları, event timeline, feature JSON, prediction history ve audit loglar ayrıldı. Böylece hem model çalıştırma hem de doktorun geçmiş tahminleri görebilmesi mümkün oldu.

### Slayt 19 - Tabloların Görevleri

| Tablo | Görev |
|---|---|
| `users` | Doktor/admin kullanıcıları |
| `patients` | Hasta ana bilgileri, yaş, kan grubu, son ziyaret |
| `visits` | Ziyaret tarihleri |
| `events` | Tanı/lab/reçete timeline kayıtları |
| `patient_features` | Modelin kullanacağı feature JSON |
| `predictions` | Tahmin geçmişi |
| `model_versions` | Model versiyon/metrik bilgisi |
| `audit_logs` | Kim hangi işlem yaptı kaydı |

İndeksler:

- `events(patient_id, event_time desc)`
- `events(event_type, code)`
- `predictions(patient_id, created_at desc)`
- `audit_logs(patient_id, created_at desc)`
- `audit_logs(actor_user_id, created_at desc)`

Konuşma:

> Event ve prediction tablolarında hasta ve zaman bazlı sorgular sık kullanılacağı için index tasarımı bu yönde yapıldı. Ayrıca imported eventler için dedupe index eklenerek tekrar importlarda aynı kayıtların çoğalması engellendi.

### Slayt 20 - API Tasarımı

Ana endpointler:

| Endpoint | Görev |
|---|---|
| `POST /auth/login` | Kullanıcı girişi |
| `GET /patients/page` | Sayfalı hasta listesi |
| `GET /patients/{id}/summary` | Hasta üst özeti |
| `GET /patients/{id}/clinical-summary` | Güncel klinik özet |
| `GET /patients/{id}/timeline` | Tanı/lab/reçete zaman çizelgesi |
| `POST /patients/{id}/events` | Manuel kayıt ekleme |
| `POST /patients/{id}/recompute-features` | Feature güncelleme |
| `POST /predictions/run` | Tahmin çalıştırma |
| `GET /patients/{id}/predictions` | Tahmin geçmişi |
| `GET /admin/audit-logs` | Audit loglar |

Konuşma:

> Frontend hiçbir zaman doğrudan veritabanına bağlanmaz. Tüm işlemler FastAPI üzerinden yapılır. Bu da güvenlik, validasyon ve audit log için gerekli bir katmandır.

### Slayt 21 - Doktor Arayüzü

Ekranlar:

1. Login ekranı
2. Genel Bakış
3. Hasta Detay
4. Klinik Özet
5. Risk Kartları
6. Timeline
7. Tahmin Geçmişi
8. Manuel Kayıt Ekleme

Hasta detayında gösterilenler:

- Yaş
- Kan grubu
- Son ziyaret
- Veri durumu
- Tanı özeti
- Lab özeti
- Reçete kullanımı
- Doktor dikkat noktaları
- 3 risk kartı
- Zaman çizelgesi
- Tahmin geçmişi

Konuşma:

> Arayüzde doktorun anlamayacağı ham feature isimlerini mümkün olduğunca gizledim. Örneğin `lab_HGB_min_365d` yerine “Son 365 günde en düşük hemoglobin değeri” gibi ifadeler kullanıldı.

### Slayt 22 - Doktor Kullanım Senaryosu

Demo akışı:

1. Doktor giriş yapar.
2. Genel bakışta hasta arar.
3. Hasta detayına girer.
4. Güncel klinik özeti inceler.
5. Risk kartlarını görür.
6. SHAP sinyallerini okur.
7. Timeline’da tanı/lab/reçete geçmişini inceler.
8. Gerekirse yeni lab/tanı/reçete kaydı ekler.
9. Feature yeniden hesaplar.
10. Tahmini tekrar çalıştırır.
11. Tahmin geçmişinden önceki sonuçları görebilir.

Konuşma:

> Bu akışta doktor sadece model skorunu görmüyor. Aynı zamanda hastanın geçmiş klinik verisini, risk nedenlerini ve önceki tahminleri aynı ekranda takip edebiliyor.

### Slayt 23 - Güvenlik ve Etik

Yapılanlar:

- Veriler anonim hasta ID ile çalışır.
- PostgreSQL kullanıcı tablosu vardır.
- Parola hash’lenir.
- SQL sorguları parametreli çalışır.
- Audit log tablosu vardır.
- Model tanı koyan sistem olarak sunulmaz.
- UI dili karar destek şeklindedir.

Sınırlamalar:

- MVP auth token hâlâ demo seviyesindedir.
- Production için JWT/session, rol bazlı backend guard, HTTPS, deployment secret yönetimi gerekir.
- Klinik kullanım için etik kurul, dış validasyon ve prospektif test gerekir.

Konuşma:

> Sağlık verisiyle çalışıldığı için güvenlik ve etik boyutu önemlidir. Bu proje anonimleştirilmiş veriyle geliştirilmiş bir akademik prototiptir. Gerçek klinik kullanım için ek güvenlik ve klinik validasyon aşamaları gerekir.

### Slayt 24 - Sınırlılıklar

Teknik sınırlılıklar:

- Tek merkez/veri kaynağı genellenebilirliği sınırlayabilir.
- Bazı hastalarda lab veya reçete verisi eksik olabilir.
- EHR kayıtları tanı ve işlem pratiğine bağlı bias içerebilir.
- SHAP nedensellik göstermez.
- Risk bandları göreli eşiklerdir, tıbbi tanı eşikleri değildir.

Model sınırlılıkları:

- AUROC orta-iyi seviyede, klinik karar için tek başına yeterli değildir.
- PR-AUC düşük görünebilir çünkü pozitif sınıflar azdır.
- Modelin prospektif klinik validasyonu yapılmamıştır.

Konuşma:

> Bu projede özellikle sınırlılıkları gizlememek önemli. Model bir yardımcı sistemdir. Üretim ortamında kullanılmadan önce başka veri setlerinde test edilmesi, kalibrasyonunun izlenmesi ve klinik uzmanlar tarafından değerlendirilmesi gerekir.

### Slayt 25 - Gelecek Çalışmalar

Planlanan geliştirmeler:

1. LLM tabanlı klinik asistan:
   - Hasta özetini doğal dille anlatma.
   - Risk sinyallerini doktor diliyle açıklama.
   - Serbest metinden yapılandırılmış event önerme.

2. Daha gelişmiş feature recompute:
   - Manuel event sonrası tam hasta bazlı feature extraction.

3. Model monitoring:
   - Drift takibi.
   - Kalibrasyon kayması.
   - Zaman içinde performans izleme.

4. Dış validasyon:
   - Farklı kurum/veri seti üzerinde test.

5. Güvenlik:
   - JWT/session.
   - Rol bazlı backend yetkilendirme.
   - HTTPS deployment.
   - Daha detaylı audit.

Konuşma:

> Sonraki aşamada LLM’i karar veren model olarak değil, açıklama ve etkileşim katmanı olarak eklemeyi planlıyorum. Risk skorunu XGBoost üretmeye devam eder; LLM sadece doktorun veriyi daha hızlı anlamasına yardımcı olur.

## 4. Teknik Diyagramlar

### 4.1. Eğitim Pipeline Diyagramı

```mermaid
flowchart TD
    A["Check-Up CSV dosyaları"] --> B["events_full.sqlite3"]
    B --> C["visits_full.sqlite3 / dx_visit_full.sqlite3"]
    C --> D["make_dataset.py"]
    D --> E["dataset_full_r2_visit_dx_mt0.csv"]
    B --> F["extract_features.py"]
    E --> F
    F --> G["features_full_r2_visit_dx_mt0_clinical_365d.csv"]
    E --> H["join_dataset_features.py"]
    G --> H
    H --> I["train_full_r2_visit_dx_mt0_clinical_365d.csv"]
    I --> J["clinical_model_workflow.py"]
    J --> K["CV raporları + SHAP feature seçimi"]
    K --> L["calibrate_clinical_models.py"]
    L --> M["Final model artefactları"]
```

### 4.2. Tahmin Çalıştırma Diyagramı

```mermaid
sequenceDiagram
    participant Doctor as Doktor
    participant UI as Next.js UI
    participant API as FastAPI
    participant DB as PostgreSQL
    participant Model as XGBoost + Calibrator

    Doctor->>UI: Tahmin Çalıştır
    UI->>API: POST /predictions/run
    API->>DB: patient_features oku
    DB-->>API: features_json
    API->>Model: I10/D50/E03 tahmin et
    Model-->>API: raw_score, calibrated_risk, SHAP
    API->>DB: predictions tablosuna kaydet
    API->>DB: audit_logs yaz
    API-->>UI: risk kartları
    UI-->>Doctor: Yüzde risk + risk bandı + sinyaller
```

### 4.3. Manuel Event Akışı

```mermaid
sequenceDiagram
    participant Doctor as Doktor
    participant UI as UI
    participant API as API
    participant DB as PostgreSQL
    participant Overlay as Feature Overlay

    Doctor->>UI: Kayıt Ekle
    UI->>API: POST /patients/{id}/events
    API->>DB: events tablosuna source=manual yaz
    API->>DB: patient_features.is_stale=true
    Doctor->>UI: Özellikleri Yeniden Hesapla
    UI->>API: POST /patients/{id}/recompute-features
    API->>DB: manual eventleri oku
    API->>Overlay: features_json üzerine uygula
    Overlay-->>API: güncel features_json
    API->>DB: patient_features güncelle
```

## 5. Hocalardan Gelebilecek Sorular ve Cevaplar

### Soru 1: Neden deep learning değil de XGBoost?

Cevap:

> Veri tabular sağlık verisi olduğu için XGBoost daha pratik ve güçlü bir başlangıçtır. Eksik değerleri yönetebilir, daha az donanım ister, SHAP ile açıklanabilir ve lisans bitirme projesi kapsamında uçtan uca sistem kurmaya daha uygundur. Derin öğrenme daha fazla veri mühendisliği, GPU maliyeti ve açıklanabilirlik problemi getirebilirdi.

### Soru 2: Leakage’i nasıl engelledin?

Cevap:

> Her satır için bir `t0` tahmin tarihi belirledim. Feature extraction sadece `t0` öncesindeki veriyi kullanıyor. Label ise `t0` sonrasındaki 365 günde ilgili ICD kodu var mı diye üretiliyor. Ayrıca aynı hastanın farklı `t0` satırları train/test karışmasın diye Group CV kullandım.

### Soru 3: Neden aynı hastadan birden fazla örnek aldın?

Cevap:

> Klinik kullanımda doktor hastayı tek bir kez değil, farklı ziyaretlerde tekrar değerlendirir. Multiple `t0`, hastanın farklı zamanlardaki klinik durumunu ayrı tahmin anı olarak temsil eder. Bu kopyalama değildir; zamana bağlı gerçek klinik örnek üretimidir.

### Soru 4: AUROC değerleri yeterli mi?

Cevap:

> Bu değerler klinik üretim sistemi için tek başına yeterlidir demiyorum. Ancak leakage kontrollü, hasta bazlı CV ile değerlendirilmiş, açıklanabilir ve kalibre edilmiş bir bitirme projesi prototipi için savunulabilir seviyededir. Klinik kullanım için dış validasyon ve prospektif test gerekir.

### Soru 5: PR-AUC neden düşük?

Cevap:

> Pozitif sınıflar çok az. Multiple t0 datasetinde pozitif oranları yaklaşık I10 için %4,21, D50 için %3,74, E03 için %2,30. Bu nedenle PR-AUC değerlerinin düşük görünmesi beklenir. Accuracy yerine AUROC ve PR-AUC birlikte raporlandı.

### Soru 6: Risk yüzdesi ne anlama geliyor?

Cevap:

> Modelin raw skoru isotonic calibration ile kalibre edilmiş risk yüzdesine çevrildi. Bu yüzde, benzer veri dağılımındaki hastalar içinde sonraki 365 gün için tahmini riski temsil eder. Bu kesin tanı veya mutlak klinik karar eşiği değildir.

### Soru 7: SHAP neden kullanıldı?

Cevap:

> SHAP, modelin tahminini hangi feature’ların ne yönde etkilediğini göstermek için kullanıldı. Doktor ekranında en etkili 5 sinyalin gösterilmesini sağlıyor. Bu, modelin tamamen kara kutu kalmasını engelliyor.

### Soru 8: Veritabanında neden JSON feature tutuldu?

Cevap:

> Model feature sayısı fazla ve model versiyonuna göre değişebilir. `patient_features.features_json` ile her hastanın model girdisi esnek biçimde saklanabiliyor. Buna karşılık klinik olaylar `events` tablosunda ilişkisel olarak tutuluyor.

### Soru 9: Manuel doktor kaydı modeli etkiliyor mu?

Cevap:

> Evet, ama doğrudan değil. Doktor event ekleyince kayıt `events` tablosuna manuel kaynaklı yazılıyor ve feature stale oluyor. Recompute çalışınca bu manuel event feature JSON’a uygulanıyor. Sonraki tahmin güncel feature ile çalışıyor.

### Soru 10: Sistem gerçek hastanede kullanılabilir mi?

Cevap:

> Mevcut hali akademik MVP/prototiptir. Gerçek kullanım için güvenlik sertleştirmesi, JWT/session yönetimi, HTTPS, dış validasyon, klinik kurul onayı, model drift takibi ve prospektif değerlendirme gerekir.

## 6. Sunumda Özellikle Vurgulanması Gereken Başarılar

1. Ham CSV verileri modellemeye uygun event timeline yapısına dönüştürüldü.
2. Leakage ve `t0` problemi doğru ele alındı.
3. Multiple `t0` ile gerçekçi hasta-ziyaret senaryosu kuruldu.
4. Aynı hastanın train/test karışması Group CV ile engellendi.
5. Klinik feature engineering yapıldı.
6. Missingness problemine özel yaklaşım uygulandı.
7. SHAP ile açıklanabilirlik eklendi.
8. Kalibrasyon ile yüzde risk üretildi.
9. PostgreSQL üzerinde hasta, event, feature, prediction, audit yapısı kuruldu.
10. FastAPI + Next.js ile doktor arayüzlü uçtan uca sistem geliştirildi.

## 7. Sunumda Dikkatli Söylenmesi Gerekenler

Yanlış ifade:

> Model hastalığı teşhis ediyor.

Doğru ifade:

> Model, sonraki 365 gün içinde ilgili ICD tanısının görülme riskini tahmin ediyor.

Yanlış ifade:

> Yüzde 8 risk kesin yüksek klinik tehlikedir.

Doğru ifade:

> Bu yüzde, kalibrasyon setindeki göreli dağılıma göre yüksek risk bandına karşılık geliyor.

Yanlış ifade:

> SHAP klinik nedenleri gösteriyor.

Doğru ifade:

> SHAP, modelin bu tahminde hangi girdilerden etkilendiğini gösteriyor; nedensellik kanıtı değildir.

Yanlış ifade:

> Sistem gerçek hastanede kullanılmaya hazır.

Doğru ifade:

> Sistem akademik MVP/prototiptir; gerçek kullanım için dış validasyon ve güvenlik sertleştirmesi gerekir.

## 8. Kısa Demo Metni

Demo sırasında şu sırayla anlat:

1. Login ekranını göster:
   - “Doktor sisteme kayıtlı hesabıyla giriş yapıyor.”

2. Genel bakış ekranını göster:
   - “Burada toplam hasta, listelenen hasta, son tahminler ve öncelikli inceleme alanı var.”

3. Hasta arama:
   - “Hasta ID yazıldıkça adaylar listeleniyor.”

4. Hasta detay:
   - “Bu ekranda doktor hastanın yaşını, kan grubunu, son ziyaretini ve veri durumunu görüyor.”

5. Klinik özet:
   - “Tanı, laboratuvar, reçete ve dikkat noktaları tek yerde gösteriliyor.”

6. Risk kartları:
   - “I10, D50 ve E03 için 365 günlük kalibre edilmiş risk gösteriliyor.”

7. SHAP sinyalleri:
   - “Buradaki sinyaller modelin bu hasta için en çok etkilendiği girdilerdir.”

8. Timeline:
   - “Hasta olayları tarih sırasıyla gösteriliyor.”

9. Kayıt ekleme:
   - “Doktor manuel tanı/lab/reçete ekleyebilir.”

10. Recompute + tahmin:
   - “Yeni kayıt sonrası feature güncellenir ve tahmin tekrar çalıştırılır.”

## 9. Tek Slaytta Proje Özeti

Eğer tek özet slaydı gerekirse:

```text
Klinik Risk Asistanı

Amaç:
Anonim hasta verilerinden doktorlara açıklanabilir 365 günlük risk tahmini sunmak.

Hedefler:
I10 Hipertansiyon, D50 Demir eksikliği anemisi, E03 Hipotiroidi.

Veri:
DX + LAB + RX kayıtları hasta bazlı zaman çizelgesine dönüştürüldü.

Model:
XGBoost + multiple t0 + StratifiedGroupKFold + SHAP + isotonic calibration.

Final AUROC:
I10: 0,7479
D50: 0,7228
E03: 0,7169

Sistem:
FastAPI + PostgreSQL + Next.js web arayüzü.

Katkı:
Sadece model değil; veri pipeline, açıklanabilirlik, kalibrasyon, tahmin geçmişi,
manuel event ve doktor arayüzü olan uçtan uca MVP.
```

## 10. Teknik Dosya Haritası

| Dosya/Klasör | Açıklama |
|---|---|
| `build_events.py` | Ham CSV’den SQLite event timeline üretimi |
| `build_visits_db.py` | Visit DB üretimi |
| `build_dx_visit_db.py` | Visit zamanlı DX DB üretimi |
| `make_dataset.py` | `t0`, label ve eligibility dataset üretimi |
| `extract_features.py` | Feature extraction |
| `join_dataset_features.py` | Dataset + feature join |
| `train_baseline.py` | Baseline XGBoost eğitim/CV |
| `clinical_model_workflow.py` | Klinik feature + SHAP seçimi workflow |
| `calibrate_clinical_models.py` | Final model + kalibrasyon |
| `artifacts_full_r2_visit_dx_mt0_clinical_calibrated` | Final model artefactları |
| `apps/api` | FastAPI backend |
| `apps/web` | Next.js frontend |
| `apps/api/migrations` | PostgreSQL şeması |
| `DESIGN.md` | UI tasarım sistemi |
| `HANDOFF.md` | Ayrıntılı proje aktarım dokümanı |

## 11. En Güçlü Teknik Katkılar

Hocalara özellikle teknik katkı olarak şu maddeler söylenebilir:

1. Sağlık verisinde zaman ve leakage kavramını merkeze alan bir modelleme hattı kuruldu.
2. Aynı hastaya ait çoklu ziyaretler için hasta bazlı Group CV uygulandı.
3. Klinik bilgiye uygun feature engineering yapıldı.
4. Eksik ölçüm problemi modelleme sürecine dahil edildi.
5. Model sadece tahmin üretmedi; SHAP ile açıklanabilir hale getirildi.
6. Kalibrasyon ile doktor ekranında yorumlanabilir risk yüzdesi üretildi.
7. Model bir web sistemine entegre edildi.
8. PostgreSQL üzerinde tahmin geçmişi ve audit log gibi gerçek sistem ihtiyaçları tasarlandı.

