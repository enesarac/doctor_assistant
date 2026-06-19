# Klinik Risk Asistanı - Ayrıntılı Proje Aktarım Dokümanı

Bu doküman, projeyi başka bir Codex hesabında veya başka bir geliştirme ortamında devam ettirebilmek için hazırlanmıştır. Genel özet değil; yapılan işlerin sırasını, deneyleri, başarılı/başarısız sonuçları, model metriklerini, veri hattını, backend/frontend durumunu ve bilinen açık noktaları içerir.

## 0. Doğrulama Notu

Bu dokümanda sayısal değerler yalnızca repo içindeki dosyalardan veya bu çalışma sırasında tekrar çalıştırılan doğrulama komutlarından alınmıştır.

Doğrulanan ana kaynaklar:

- `dataset_full_r2_visit_dx_mt0.csv`
- `train_full_r2_visit_dx_mt0_mw_nodxdb_365d.csv`
- `train_full_r2_visit_dx_mt0_clinical_365d.csv`
- `artifacts_full_r2_visit_dx_cv5_xgb/report.json`
- `artifacts_full_r2_visit_dx_mt0_mw_nodxdb_cv5_xgb/report.json`
- `artifacts_full_r2_visit_dx_mt0_mw_nodxdb_cv5_xgb_misskeep/report.json`
- `artifacts_full_r2_visit_dx_mt0_mw_nodxdb_cv5_xgb_misskeep_ind/report.json`
- `artifacts_full_r2_visit_dx_mt0_clinical/cv_report_clinical_full.json`
- `artifacts_full_r2_visit_dx_mt0_clinical/cv_report_clinical_selected.json`
- `artifacts_full_r2_visit_dx_mt0_clinical_calibrated/model_card.json`
- `extract_features.py`
- `make_dataset.py`
- `train_baseline.py`
- `clinical_model_workflow.py`
- `calibrate_clinical_models.py`
- `apps/api`
- `apps/web`

Doğrulanamayan veya özellikle yazılmayan noktalar:

- Ham `events_full.sqlite3` toplam event sayısı bu aktarım sırasında yeniden hesaplanmadı; sorgu 120 saniyede bitmedi. Bu yüzden bu dokümana ham event toplamı yazılmadı.
- Önceki sohbetlerde konuşulan ama repo artefactı ile doğrulanamayan sayılar burada kesin sonuç gibi yazılmadı.
- Gerçek PostgreSQL parolası güvenlik nedeniyle bu dokümana yazılmadı. Komutlarda `PAROLA` placeholder olarak bırakıldı.

## 1. Projenin Amacı

Amaç, anonimleştirilmiş hasta verileri üzerinden doktorlara yardımcı olacak bir klinik karar destek sistemi geliştirmektir.

Sistem üç temel risk hedefi için 365 günlük tahmini risk üretir:

| ICD | Klinik hedef | Açıklama |
|---|---|---|
| `I10` | Hipertansiyon | Hastada sonraki 365 gün içinde I10 tanısı görülme riski |
| `D50` | Demir eksikliği anemisi | Hastada sonraki 365 gün içinde D50 tanısı görülme riski |
| `E03` | Hipotiroidi | Hastada sonraki 365 gün içinde E03 tanısı görülme riski |

Bu sistem tanı koyan bir sistem değildir. Kullanım dili ve UI buna göre tasarlandı:

- “Hastalık var” denmez.
- “Risk sinyali”, “365 günlük tahmini risk”, “doktor için dikkat noktası” gibi karar destek dili kullanılır.
- Nihai klinik karar doktora aittir.

## 2. Başlangıç Kararları

İlk fikir, ham sağlık verilerindeki zor veri temizliği ve feature engineering yükünü azaltmak için derin öğrenme tabanlı bir yaklaşım kullanmaktı. Ancak proje kapsamı, donanım maliyeti, lisans bitirme projesi gerçekçiliği ve yorumlanabilirlik ihtiyacı nedeniyle şu çizgiye geçildi:

1. Önce klasik ML/XGBoost tabanlı güçlü bir baseline kur.
2. Leakage riskini doğru yönet.
3. Feature engineering tarafını klinik anlamı olan sinyallerle güçlendir.
4. SHAP ile açıklanabilirlik üret.
5. Kalibrasyon ile doktor ekranında yüzde risk göster.
6. Sonra bunu backend + PostgreSQL + web UI ile uçtan uca sisteme bağla.

Derin öğrenme modeli bu aşamada eğitilmedi. LLM tarafı daha sonra eklenecek opsiyonel klinik asistan katmanı olarak planlandı.

## 3. Veri Kaynakları ve İlk Keşif

Projede iki ana veri klasörü var:

- `Ex - Data`: küçük örnek veri.
- `Check-Up - Data`: daha büyük veri seti.

Tekrar doğrulanan hasta/satır sayıları:

| Kaynak | Dosya sayısı | Satır sayısı | Tekil hasta sayısı |
|---|---:|---:|---:|
| `Ex - Data/Ex_Anadata/*.csv` | 1 | 31.926 | 390 |
| `Check-Up - Data/Check_Up_Anadata/*.csv` | 6 | 5.888.069 | 210.314 |

İlk küçük örnek veri, model eğitimi için yetersiz kaldı. Bu yüzden ana geliştirme hattı `Check-Up - Data` üzerinden ilerledi.

## 4. Event Timeline Mantığı

Ham veriler farklı dosyalarda duruyordu:

- Tanılar: `DX`
- Laboratuvar sonuçları: `LAB`
- Reçeteler/ilaçlar: `RX`

Bunlar modellemeye uygun hale getirmek için tek bir olay zaman çizelgesine dönüştürüldü:

| Kolon | Anlamı |
|---|---|
| `patient_id` | Anonim hasta ID |
| `event_time` | Olay tarihi |
| `event_type` | `DX`, `LAB` veya `RX` |
| `code` | ICD kodu, lab adı/kodu veya ilaç adı/kodu |
| `value_num` | Lab sayısal sonucu varsa |
| `value_text` | Reçete/ilaç metni veya ek metin |
| `unit` | Lab birimi varsa |
| `refmin/refmax` | Referans aralığı varsa |
| `source` | `imported` veya `manual` |

Bu yapı normaldir: bir satır tanı satırıysa lab kolonları boş olabilir; bir satır reçete satırıysa tanı/lab değerleri boş olabilir. Önemli olan aynı hastanın tüm olaylarının `patient_id` ve zaman üzerinden aynı timeline içine girmesidir.

Ana SQLite event dosyası:

- `events_full.sqlite3`

Visit/tanı zamanını düzenlemek için ek SQLite dosyaları da üretildi:

- `visits_full.sqlite3`
- `dx_visit_full.sqlite3`

## 5. Leakage ve `t0` Tasarımı

Leakage, modelin tahmin anından sonra oluşmuş bilgileri eğitimde feature olarak görmesidir. Bu projede temel kural:

> `t0` tarihinden sonraki hiçbir bilgi feature tarafına girmeyecek.

`t0`, modelin “bu anda tahmin yapıyorum” dediği tarihtir.

İlk yaklaşımda `t0`, cutoff sonrası ilk event gibi daha mekanik bir tarihti. Sonra daha klinik anlamlı hale getirildi:

- `t0` ziyaret/başvuru zamanı gibi düşünülmelidir.
- `t0` adayları visit/tanı zamanlarından seçildi.
- Feature penceresi `t0` öncesini kullanır.
- Label penceresi `t0` sonrasındaki 365 günü kullanır.

Kullanılan temel parametreler:

| Parametre | Değer |
|---|---:|
| Cutoff | `2018-01-01` |
| History window | 365 gün |
| Label horizon | 365 gün |
| Minimum geçmiş event | 50 |
| Minimum takip/label window event | 10 |
| Max `t0` / hasta | 3 |
| Minimum iki `t0` arası | 180 gün |
| Label modu | `per_label incident` |

`per_label incident` şu anlama gelir:

- Hasta `I10` tanısını `t0` öncesinde zaten aldıysa, bu satır `I10` eğitimi için kullanılmaz.
- Ama aynı satır `D50` veya `E03` için hâlâ kullanılabilir.
- Böylece “pre-existing hastalığı tekrar tahmin etme” hatası azaltıldı.

## 6. Tek `t0` Deneyi

Tek `t0` yaklaşımında her hasta için bir örnek üretildi.

Rapor:

- `artifacts_full_r2_visit_dx_cv5_xgb/report.json`

Veri:

- `train_full_r2_visit_dx_365d.csv`

Doğrulanan sonuç:

| Label | Satır | Pozitif | Pozitif oranı | AUROC mean | AUROC std | PR-AUC mean | PR-AUC std |
|---|---:|---:|---:|---:|---:|---:|---:|
| `I10` | 28.554 | 1.927 | 0,067486 | 0,726744 | 0,010148 | 0,228214 | 0,006085 |
| `D50` | 28.554 | 1.551 | 0,054318 | 0,729533 | 0,016648 | 0,149041 | 0,008602 |
| `E03` | 28.554 | 1.152 | 0,040345 | 0,710869 | 0,013145 | 0,121252 | 0,011321 |

Bu deneyde CV tipi:

- `StratifiedKFold`

Sınırlama:

- Her hasta tek satır olduğu için hasta karışımı problemi daha azdı.
- Ama gerçek klinik kullanımda aynı hastanın farklı ziyaretlerinde tekrar risk hesaplanması beklenir.
- Bu yüzden sonraki aşamada multiple `t0` tasarımına geçildi.

## 7. Multiple `t0` Deneyi

Amaç, aynı hastanın farklı uygun ziyaretlerini ayrı tahmin anları yapmak ve gerçekçi eğitim örneği sayısını artırmaktı.

Üretilen ana dataset:

- `dataset_full_r2_visit_dx_mt0.csv`

Doğrulanan şekil:

| Dosya | Satır | Tekil hasta | Kolon |
|---|---:|---:|---:|
| `dataset_full_r2_visit_dx_mt0.csv` | 122.176 | 66.708 | 7 |

Label dağılımı:

| Label | Kullanılabilir satır | Pozitif | Negatif | Pozitif oranı |
|---|---:|---:|---:|---:|
| `I10` | 106.617 | 4.484 | 102.133 | 0,042057 |
| `D50` | 109.360 | 4.095 | 105.265 | 0,037445 |
| `E03` | 110.912 | 2.555 | 108.357 | 0,023036 |

Bu aşamada klasik `StratifiedKFold` bırakıldı ve `StratifiedGroupKFold` kullanıldı.

Sebep:

- Aynı hastadan birden fazla `t0` satırı vardır.
- Aynı hasta hem train hem test fold’una girerse leakage olur.
- `groups = patient_id` verilerek aynı hasta sadece train veya test tarafında kalır.

Bu değişiklik problemi daha gerçekçi ama daha zor hale getirdi. Özellikle `D50` ve `E03` için tek `t0` skorlarından daha düşük görünmesinin ana nedeni budur: artık model aynı hastayı farklı fold’larda görüp avantaj kazanamaz.

## 8. İlk Multiple `t0` XGBoost Sonucu

Rapor:

- `artifacts_full_r2_visit_dx_mt0_mw_nodxdb_cv5_xgb/report.json`

Veri:

- `train_full_r2_visit_dx_mt0_mw_nodxdb_365d.csv`

Doğrulanan veri şekli:

| Dosya | Satır | Tekil hasta | Kolon |
|---|---:|---:|---:|
| `features_full_r2_visit_dx_mt0_mw_nodxdb_365d.csv` | 122.176 | - | 466 |
| `train_full_r2_visit_dx_mt0_mw_nodxdb_365d.csv` | 122.176 | 66.708 | 471 |

Model/CV:

- Model: XGBoost classifier.
- CV: 5-fold `StratifiedGroupKFold`.
- `scale_pos_weight`: `off`.

Sonuç:

| Label | AUROC mean | AUROC std | PR-AUC mean | PR-AUC std |
|---|---:|---:|---:|---:|
| `I10` | 0,732555 | 0,009759 | 0,157372 | 0,010273 |
| `D50` | 0,707496 | 0,009595 | 0,096828 | 0,004653 |
| `E03` | 0,696222 | 0,014615 | 0,078451 | 0,006339 |

Yorum:

- `I10`, tek `t0` yaklaşımına göre biraz iyileşti.
- `D50` ve `E03`, tek `t0` raporundan düşük göründü.
- Ancak karşılaştırma birebir aynı problem değildir; multiple `t0 + group CV` daha gerçekçi ve daha zordur.

## 9. Missingness Deneyleri

Sağlık verisinde “ölçüm yokluğu” da bilgi taşıyabilir. Örneğin eGFR hiç ölçülmemiş olması da hasta profili hakkında sinyal olabilir.

Bu yüzden iki ek deneme yapıldı:

1. NaN değerleri XGBoost’a olduğu gibi bırakmak: `missing_strategy=keep`.
2. Buna ek olarak her eksik kolon için `_is_missing` indicator eklemek.

### 9.1. NaN Keep

Rapor:

- `artifacts_full_r2_visit_dx_mt0_mw_nodxdb_cv5_xgb_misskeep/report.json`

Sonuç:

| Label | AUROC mean | AUROC std | PR-AUC mean | PR-AUC std |
|---|---:|---:|---:|---:|
| `I10` | 0,734496 | 0,009600 | 0,157882 | 0,010909 |
| `D50` | 0,707888 | 0,008605 | 0,096926 | 0,005435 |
| `E03` | 0,695336 | 0,012484 | 0,081046 | 0,008346 |

Yorum:

- `I10` ve `D50` küçük iyileşti.
- `E03` AUROC çok az düştü ama PR-AUC arttı.

### 9.2. NaN Keep + Missing Indicators

Rapor:

- `artifacts_full_r2_visit_dx_mt0_mw_nodxdb_cv5_xgb_misskeep_ind/report.json`

Bu rapor sonraki geliştirmeler için baseline kabul edildi.

Sonuç:

| Label | AUROC mean | AUROC std | PR-AUC mean | PR-AUC std |
|---|---:|---:|---:|---:|
| `I10` | 0,736651 | 0,009194 | 0,160074 | 0,012027 |
| `D50` | 0,707884 | 0,007701 | 0,097276 | 0,004867 |
| `E03` | 0,697062 | 0,016223 | 0,078690 | 0,007754 |

Yorum:

- En iyi “pre-clinical-feature” baseline budur.
- `I10=0,7367`, `D50=0,7079`, `E03=0,6971` referans skorları bu aşamadan geldi.

## 10. Klinik Feature Geliştirme

Sadece sayım tabanlı feature’lar yeterli görülmedi. Klinik sinyale daha yakın feature’lar eklendi.

Yeni feature dosyası:

- `features_full_r2_visit_dx_mt0_clinical_365d.csv`

Yeni train dosyası:

- `train_full_r2_visit_dx_mt0_clinical_365d.csv`

Doğrulanan şekil:

| Dosya | Satır | Kolon |
|---|---:|---:|
| `features_full_r2_visit_dx_mt0_clinical_365d.csv` | 122.176 | 676 |
| `train_full_r2_visit_dx_mt0_clinical_365d.csv` | 122.176 | 681 |

Eklenen ana feature grupları:

### 10.1. Multi-window feature’lar

Pencereler:

- 30 gün
- 90 gün
- 180 gün
- 365 gün

Örnekler:

- `dx_count_30d`
- `dx_unique_365d`
- `lab_HGB_last_365d`
- `rx_iron_any_90d`

### 10.2. ICD komorbidite grupları

ICD kodlarından türetilen komorbidite grupları:

- `diabetes`
- `thyroid`
- `anemia`
- `ckd`
- `heart_failure`
- `ischemic_heart`
- `stroke`
- `lipid`
- `obesity`
- `copd`
- `malignancy`
- `liver`
- `depression`

Örnek feature’lar:

- `comorb_thyroid_any_365d`
- `comorb_anemia_count_365d`
- `comorb_total_groups_365d`

### 10.3. Lab feature’ları

Lab grupları hedeflere göre anlamlı olacak şekilde eşlendi:

- Hemogram/anemi: `HGB`, `HCT`, `MCV`, `RDW_CV`
- Demir: `FERRITIN`, `IRON`, `TRANSFERRIN`, `B12`
- Tiroid: `TSH`, `FT4`, `FT3`
- Kardiyometabolik: `GLU_FASTING`, `TRIGLYCERIDE`, `CHOL_TOTAL`, `CHOL_HDL`, `CHOL_LDL`
- Böbrek: `CREATININE`, `EGFR`

Üretilen özetler:

- Ölçüm sayısı: `n`
- Son değer: `last`
- Ortalama: `mean`
- Minimum: `min`
- Maksimum: `max`
- Standart sapma: `std`
- Son ölçümden beri gün: `days_since_last`
- Son değer ile önceki değer farkı: `delta_last_prev`
- Günlük trend: `slope_per_day`

### 10.4. Klinik eşik feature’ları

Örnek eşikler:

- `HGB_low_lt12`
- `HGB_low_lt13`
- `MCV_low_lt80`
- `RDW_high_gt14_5`
- `FERRITIN_low_lt30`
- `IRON_low_lt60`
- `TSH_low_lt0_4`
- `TSH_high_gt4`
- `TSH_high_gt10`
- `FT4_low`
- `FT4_high`
- `EGFR_low_lt60`
- `LDL_high_ge130`
- `TG_high_ge150`
- `CHOL_high_ge200`
- `GLU_FASTING_high_ge100`
- `GLU_FASTING_diabetes_ge126`

FT4 için birim kontrolü yapıldı:

- `pmol/L` için düşük/yüksek eşik farklı.
- `ng/dL` için düşük/yüksek eşik farklı.
- Birim bilinmiyorsa ilgili flag boş bırakılır.

### 10.5. Reçete feature’ları

Reçete/ilaç grupları:

- `rx_iron`
- `rx_thyroid`
- `rx_antihypertensive`
- `rx_statin`
- `rx_antidiabetic`
- `rx_b12_folate`
- `rx_diuretic`
- `rx_antiplatelet`

Üretilen özetler:

- `any_90d`
- `any_365d`
- `count_90d`
- `count_365d`
- `active_months_365d`
- `days_since_last_365d`

## 11. Klinik Feature Sonuçları

### 11.1. Tüm Klinik Feature Seti

Rapor:

- `artifacts_full_r2_visit_dx_mt0_clinical/cv_report_clinical_full.json`

CV:

- 5-fold `StratifiedGroupKFold`
- `missing_strategy=keep`
- `add_missing_indicators=True`

Sonuç:

| Label | Kullanılabilir satır | AUROC mean | AUROC std | PR-AUC mean | PR-AUC std |
|---|---:|---:|---:|---:|---:|
| `I10` | 106.617 | 0,746297 | 0,008739 | 0,171890 | 0,014104 |
| `D50` | 109.360 | 0,722237 | 0,009082 | 0,112818 | 0,005860 |
| `E03` | 110.912 | 0,716988 | 0,015567 | 0,093997 | 0,006820 |

Baseline’a göre AUROC farkı:

| Label | Baseline | Klinik full | Fark |
|---|---:|---:|---:|
| `I10` | 0,7367 | 0,746297 | +0,009597 |
| `D50` | 0,7079 | 0,722237 | +0,014337 |
| `E03` | 0,6971 | 0,716988 | +0,019888 |

### 11.2. SHAP ile Seçilmiş Feature Seti

Her label için SHAP `mean_abs_shap` değerine göre en yüksek 150 feature seçildi.

Rapor:

- `artifacts_full_r2_visit_dx_mt0_clinical/cv_report_clinical_selected.json`

Seçim dosyaları:

- `artifacts_full_r2_visit_dx_mt0_clinical/selected_features_label_I10.json`
- `artifacts_full_r2_visit_dx_mt0_clinical/selected_features_label_D50.json`
- `artifacts_full_r2_visit_dx_mt0_clinical/selected_features_label_E03.json`

Feature importance dosyaları:

- `artifacts_full_r2_visit_dx_mt0_clinical/feature_importance_label_I10.csv`
- `artifacts_full_r2_visit_dx_mt0_clinical/feature_importance_label_D50.csv`
- `artifacts_full_r2_visit_dx_mt0_clinical/feature_importance_label_E03.csv`

Sonuç:

| Label | Kullanılabilir satır | AUROC mean | AUROC std | PR-AUC mean | PR-AUC std |
|---|---:|---:|---:|---:|---:|
| `I10` | 106.617 | 0,747868 | 0,009169 | 0,173266 | 0,013917 |
| `D50` | 109.360 | 0,722765 | 0,010608 | 0,113884 | 0,004637 |
| `E03` | 110.912 | 0,716850 | 0,013498 | 0,095816 | 0,006564 |

Baseline’a göre AUROC farkı:

| Label | Baseline | Klinik selected | Fark |
|---|---:|---:|---:|
| `I10` | 0,7367 | 0,747868 | +0,011168 |
| `D50` | 0,7079 | 0,722765 | +0,014865 |
| `E03` | 0,6971 | 0,716850 | +0,019750 |

Yorum:

- Klinik feature’lar anlamlı artış sağladı.
- SHAP ile 150 feature seçimi, tüm feature setine göre performansı korudu ve hatta `I10`/`D50` için az da olsa artırdı.
- Bu yüzden final model artefactları seçilmiş 150 feature ile üretildi.

## 12. SHAP Açıklanabilirlik

SHAP burada iki amaçla kullanıldı:

1. Eğitim sonrası hangi feature’ların genel olarak önemli olduğunu görmek.
2. Hasta bazında risk kartlarında en etkili 5 sinyali göstermek.

Önemli ayrım:

- Risk yüzdesini sadece ekranda görünen 5 sinyal belirlemez.
- Model, seçilmiş 150 feature’ın tamamını kullanır.
- Ekrandaki 5 sinyal, o hasta ve o label için mutlak SHAP katkısı en yüksek olan 5 feature’dır.

Örnek en önemli global feature’lar:

### `I10`

| Sıra | Feature | mean_abs_shap |
|---:|---|---:|
| 1 | `lab_EGFR_max_365d` | 0,14517945 |
| 2 | `lab_EGFR_last_365d` | 0,08733133 |
| 3 | `dx_count_30d` | 0,085533656 |
| 4 | `dx_count_365d` | 0,072363876 |
| 5 | `lab_EGFR_mean_365d` | 0,067324094 |

### `D50`

| Sıra | Feature | mean_abs_shap |
|---:|---|---:|
| 1 | `dx_unique_365d` | 0,24561442 |
| 2 | `comorb_anemia_any_365d` | 0,1286221 |
| 3 | `dx_count_365d` | 0,11763844 |
| 4 | `lab_HGB_min_365d` | 0,096229665 |
| 5 | `dx_unique_180d` | 0,08506156 |

### `E03`

| Sıra | Feature | mean_abs_shap |
|---:|---|---:|
| 1 | `dx_unique_365d` | 0,25013974 |
| 2 | `comorb_thyroid_any_365d` | 0,18852557 |
| 3 | `dx_count_30d` | 0,15662456 |
| 4 | `dx_count_365d` | 0,12652263 |
| 5 | `dx_unique_180d` | 0,062301148 |

SHAP yönü için önemli uyarı:

- “Tiroid ilişkili tanı varlığı riski azaltıyor” gibi görünen durumlar bazen saçma görünebilir.
- Bu, modelin veri içindeki korelasyonu öğrenmesinden kaynaklanır; klinik nedensellik anlamına gelmez.
- Özellikle hedefe yakın aile feature’ları dikkatle yorumlanmalıdır.
- UI tarafında bu nedenle “risk sinyali” dili kullanıldı; kesin klinik açıklama yapılmadı.

## 13. Kalibrasyon

Doktor ekranında yüzde risk gösterileceği için sadece AUROC yetmez. Modelin ürettiği skorun olasılık gibi yorumlanabilmesi için kalibrasyon eklendi.

Kalibrasyon scripti:

- `calibrate_clinical_models.py`

Final artefact klasörü:

- `artifacts_full_r2_visit_dx_mt0_clinical_calibrated`

Kalibrasyon tasarımı:

- `StratifiedGroupKFold` içinden ilk fold kalibrasyon holdout’u olarak kullanıldı.
- Aynı hasta train ve kalibrasyon tarafına karışmadı.
- Pozitif örnek sayısı yeterli olduğu için `isotonic` kalibrasyon kullanıldı.
- Kalibratörler `joblib` ile kaydedildi.
- Final XGBoost modelleri `.json` olarak kaydedildi.

Final model dosyaları:

- `model_label_I10.json`
- `model_label_D50.json`
- `model_label_E03.json`
- `calibrator_label_I10.joblib`
- `calibrator_label_D50.joblib`
- `calibrator_label_E03.joblib`
- `risk_thresholds_label_I10.json`
- `risk_thresholds_label_D50.json`
- `risk_thresholds_label_E03.json`
- `model_card.json`

Kalibrasyon sonuçları:

| Label | Calibration n | Positif | Positif oranı | Raw AUROC | Calibrated AUROC | Raw PR-AUC | Calibrated PR-AUC | Raw Brier | Calibrated Brier | Raw ECE | Calibrated ECE |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `I10` | 21.324 | 897 | 0,042065 | 0,745484 | 0,749838 | 0,169702 | 0,166080 | 0,037635 | 0,037364 | 0,002215 | 0,000000003 |
| `D50` | 21.872 | 819 | 0,037445 | 0,733122 | 0,736576 | 0,118746 | 0,117509 | 0,034715 | 0,034488 | 0,002249 | 0,000000002 |
| `E03` | 22.183 | 511 | 0,023036 | 0,706441 | 0,712352 | 0,086612 | 0,082956 | 0,021872 | 0,021746 | 0,002451 | 0,000000479 |

Yorum:

- Kalibrasyon AUROC’yi değiştirmek için değil, risk yüzdesini daha güvenilir göstermek için eklendi.
- `I10` ve `D50` için kalibrasyon AUROC’yi de artırdı.
- `E03` için kalibrasyon AUROC artışı var, PR-AUC ise biraz düştü.
- Brier ve ECE kalibrasyon sonrası iyileşti.

Risk bandı eşikleri:

| Label | Düşük üst sınır | Orta başlangıç | Orta üst sınır | Yüksek başlangıç |
|---|---:|---:|---:|---:|
| `I10` | 0,031935 | 0,031935 | 0,076522 | 0,076522 |
| `D50` | 0,039845 | 0,039845 | 0,080808 | 0,080808 |
| `E03` | 0,022913 | 0,022913 | 0,044484 | 0,044484 |

Bu eşikler mutlak tıbbi eşik değildir. Kalibrasyon setindeki skor dağılımına göre göreli risk gruplarıdır. Örneğin `E03` için `%5,8` risk yüksek görünebilir; çünkü veri setinde E03 pozitif oranı düşüktür ve bu risk diğer hastalara göre üst dilimdedir.

## 14. Başarılı ve Başarısız / Az Faydalı Deneyler

### Başarılı kararlar

1. `Check-Up - Data` ana veri setine geçmek:
   - Küçük örnek veri model eğitimi için yetersizdi.
   - Büyük veriyle 66.708 hastalık multiple `t0` eğitim kümesi oluştu.

2. Multiple `t0 + StratifiedGroupKFold`:
   - Daha gerçekçi klinik senaryo sağladı.
   - Aynı hastanın train/test karışması engellendi.

3. Missingness’i korumak:
   - NaN değerleri sıfıra çevirmek yerine XGBoost’a bırakmak daha uygun oldu.
   - Missing indicator eklemek en iyi pre-clinical baseline’ı verdi.

4. Klinik feature’lar:
   - Üç hedefte de AUROC artışı sağladı.
   - En büyük artış `E03` tarafında oldu.

5. SHAP feature seçimi:
   - 676 feature’dan label başına 150 feature’a düşülmesine rağmen performans korundu.
   - UI’da açıklanabilir risk sinyali üretmek mümkün oldu.

6. Kalibrasyon:
   - Doktor ekranında yüzde risk göstermek için gerekli altyapı sağlandı.
   - Brier/ECE raporlandı.

### Başarısız veya beklenen katkıyı vermeyen noktalar

1. Küçük örnek veriyle modelleme:
   - Hasta sayısı ve pozitif örnek sayısı düşük olduğu için ana model eğitimi için uygun değildi.

2. Tek `t0` senaryosuna göre başarı yorumu:
   - Tek `t0` bazı label’larda daha yüksek göründü.
   - Ancak daha kolay ve klinik kullanıma daha az uygun bir değerlendirmeydi.

3. Hiperparametre taraması:
   - Projede `hyperparam_search_xgb.py` var.
   - Konuşma sürecinde hiperparametre değişikliklerinin sınırlı etki verdiği için yok sayılması kararlaştırıldı.
   - Bu repo içinde ayrı bir hyperparameter search sonuç JSON’u bulunmadı; bu yüzden kesin metrik yazılmadı.

4. Ham SQLite toplam event sayısını yeniden hesaplama:
   - Bu doküman hazırlanırken `events_full.sqlite3` üzerinde toplam sayım denemesi 120 saniyede tamamlanmadı.
   - Bu teknik bir doğrulama kısıtıdır; model artefactlarını etkilemez.

## 15. Backend Mimarisi

Backend:

- FastAPI
- PostgreSQL
- XGBoost artefact loader
- Klinik özet servisi
- Manual event overlay
- Audit log altyapısı

Ana klasör:

- `apps/api`

Önemli dosyalar:

| Dosya | Görev |
|---|---|
| `apps/api/app/main.py` | FastAPI app, CORS, router kayıtları |
| `apps/api/app/postgres_store.py` | PostgreSQL veri erişimi |
| `apps/api/app/store.py` | Demo/in-memory store |
| `apps/api/app/services/model_service.py` | XGBoost model + kalibratör yükleme, prediction |
| `apps/api/app/clinical_summary.py` | Güncel klinik özet üretimi |
| `apps/api/app/feature_overlay.py` | Manuel eventlerin feature’a etkisini hesaplama |
| `apps/api/app/security.py` | PBKDF2 password hash/verify |
| `apps/api/app/routers/auth.py` | Login endpointleri |
| `apps/api/app/routers/patients.py` | Hasta, timeline, summary, event endpointleri |
| `apps/api/app/routers/predictions.py` | Tahmin çalıştırma |
| `apps/api/app/routers/admin.py` | Admin listeleme endpointleri |

Ana endpointler:

| Endpoint | İşlev |
|---|---|
| `GET /health` | API sağlık kontrolü |
| `POST /auth/login` | Veritabanındaki kullanıcı ile giriş |
| `GET /patients` | Hasta arama |
| `GET /patients/page` | Sayfalı hasta listesi |
| `GET /patients/stats/summary` | Dashboard istatistikleri |
| `GET /patients/{patient_id}/summary` | Hasta üst özeti |
| `GET /patients/{patient_id}/clinical-summary` | Güncel klinik özet |
| `GET /patients/{patient_id}/timeline` | Hasta olay zaman çizelgesi |
| `GET /patients/{patient_id}/features` | Hasta feature JSON |
| `POST /patients/{patient_id}/events` | Manuel DX/LAB/RX event ekleme |
| `POST /patients/{patient_id}/recompute-features` | Manuel event sonrası feature güncelleme |
| `GET /patients/{patient_id}/predictions` | Tahmin geçmişi |
| `POST /predictions/run` | Risk tahmini çalıştırma |
| `GET /admin/users` | Kullanıcı listesi |
| `GET /admin/audit-logs` | Audit log listesi |
| `GET /admin/model-versions` | Model versiyonu bilgisi |
| `GET /admin/risk-thresholds` | Risk bandı eşikleri |

## 16. PostgreSQL Şeması

Migration dosyaları:

- `apps/api/migrations/001_initial.sql`
- `apps/api/migrations/002_patient_demographics.sql`
- `apps/api/migrations/003_events_import_dedupe.sql`

Ana tablolar:

| Tablo | Görev |
|---|---|
| `users` | Doktor/admin kullanıcıları |
| `patients` | Hasta ana kaydı, yaş, kan grubu, ilk/son görülme |
| `visits` | Ziyaret zamanları |
| `events` | DX/LAB/RX ham ve manuel klinik kayıtlar |
| `patient_features` | Model feature JSON’ları |
| `predictions` | Tahmin geçmişi |
| `model_versions` | Model artefact/metrik bilgisi |
| `audit_logs` | Kullanıcı işlemleri |

Performans ve güvenlik için yapılanlar:

- `events(patient_id, event_time desc)` index’i var.
- `events(event_type, code)` index’i var.
- `predictions(patient_id, created_at desc)` index’i var.
- `audit_logs(patient_id, created_at desc)` index’i var.
- `audit_logs(actor_user_id, created_at desc)` index’i var.
- Imported event dedupe için unique partial index var.
- SQL sorguları `psycopg` parametreleriyle çalışır; string birleştirme ile kullanıcı girdisi SQL’e sokulmaz.
- Parola hash’i PBKDF2-SHA256 ile üretilir.

MVP güvenlik sınırı:

- Login gerçek veritabanı kullanıcısına bakar.
- Ancak access token hâlâ `demo-{role}-token` formatındadır; production JWT/session değildir.
- Production seviyesine çıkarmak için JWT, token expiry, refresh, CSRF/cookie stratejisi ve rol bazlı backend guard eklenmelidir.

## 17. Import Scriptleri

| Script | Görev |
|---|---|
| `apps/api/scripts/import_features.py` | Train CSV’den `patients` ve `patient_features` import eder |
| `apps/api/scripts/import_events.py` | SQLite event DB’den PostgreSQL `events` tablosuna import eder |
| `apps/api/scripts/import_demographics.py` | Hasta yaş/kan grubu bilgilerini import eder |
| `apps/api/scripts/create_user.py` | Doktor/admin kullanıcı oluşturur veya günceller |

Örnek komutlar:

```powershell
cd C:\Users\esara\Downloads\bitirme_1
.\.venv\Scripts\Activate.ps1
$env:DATABASE_URL="postgresql://postgres:PAROLA@localhost:5432/clinical_assistant"
```

Kullanıcı oluşturma:

```powershell
python apps/api/scripts/create_user.py --email dr.ahmet@hastane.com --role doctor --password PAROLA
python apps/api/scripts/create_user.py --email admin@hastane.com --role admin --password PAROLA
```

Feature import:

```powershell
python apps/api/scripts/import_features.py --train-csv train_full_r2_visit_dx_mt0_clinical_365d.csv
```

Event import:

```powershell
python apps/api/scripts/import_events.py --sqlite-db events_full.sqlite3
```

Demografi import:

```powershell
python apps/api/scripts/import_demographics.py
```

Konuşma sürecinde karşılaşılan import sorunları:

- `ModuleNotFoundError: No module named 'psycopg'`
  - Çözüm: doğru Python ortamına `psycopg[binary]` kurulmalı veya `.venv` aktif olmalı.
- `fe_sendauth: no password supplied`
  - Çözüm: `DATABASE_URL` içinde kullanıcı/parola açıkça verilmeli.
- `password authentication failed`
  - Çözüm: PostgreSQL kullanıcısının gerçek parolasıyla `DATABASE_URL` güncellenmeli.

## 18. Prediction Akışı

Doktor hasta detayında tahmin çalıştırınca akış:

1. Frontend `POST /predictions/run` çağırır.
2. Backend hastanın en güncel feature JSON’ını alır.
3. Eğer manuel eventler varsa ve feature stale ise önce recompute gerekebilir.
4. `ModelService` ilgili label modelini yükler.
5. Her label için seçilmiş 150 feature alınır.
6. XGBoost raw skor üretir.
7. Kalibratör raw skoru yüzde riske dönüştürür.
8. Risk bandı threshold dosyasına göre `low/medium/high` olur.
9. SHAP katkıları hesaplanır.
10. En yüksek mutlak SHAP katkılı 5 feature UI’a döner.
11. Tahmin PostgreSQL `predictions` tablosuna kaydedilir.
12. Audit log yazılır.

Önemli düzeltme:

- Kalibratör `.joblib` içinde `{type, model}` dict formatında kaydediliyordu.
- İlk kullanımda `dict` üzerinde `.predict()` çağrıldığı için hata alınmıştı.
- `ModelService._unwrap_calibrator()` ile gerçek model objesi çıkarılarak düzeltildi.

## 19. Manuel Eventlerin Modele Etkisi

Doktor UI’dan event ekleyebilir:

- Diagnosis
- Lab Result
- Medication

Event eklenince:

1. PostgreSQL `events` tablosuna `source=manual` olarak yazılır.
2. `patient_features.is_stale=true` yapılır.
3. UI “veri güncel değil” durumunu gösterebilir.
4. Doktor `Recompute Features` çalıştırır.
5. `feature_overlay.py`, manuel eventleri mevcut feature JSON üzerine uygular.
6. Sonraki prediction bu güncellenmiş feature ile çalışır.

Bu yüzden manuel eventler modeli doğrudan anlık değiştirmez; ancak feature recompute sonrası tahmin skorunu etkiler.

## 20. Frontend Mimarisi

Frontend:

- Next.js 15
- React 18
- TypeScript
- CSS: `apps/web/app/globals.css`
- Ana ekran kodu: `apps/web/app/page.tsx`

Paketler:

- `next`: `15.5.18`
- `react`: `18.3.1`
- `react-dom`: `18.3.1`
- `typescript`: `^5.6.0`

UI dili:

- Türkçe/İngilizce dil desteği var.
- Varsayılan kullanım Türkçe olacak şekilde tasarlandı.
- Kullanıcı topbar’dan `TR/EN` değiştirebilir.

Tasarım sistemi:

- `DESIGN.md` referans alındı.
- Font: modern sans-serif çizgi.
- Klinik dashboard hissi.
- Sol sidebar kaldırıldı.
- Üst bar, genel bakış ve hasta detay ekranları sadeleştirildi.
- IT/hammadde feature isimleri doktora direkt gösterilmemeye çalışıldı.

## 21. UI Ekranları ve Yapılanlar

### 21.1. Login ekranı

Yeni tasarım:

- Ortada marka ikonu.
- Başlık: `Klinik Risk Asistanı`
- Alt başlık: `Doktor Karar Destek Sistemi`
- E-posta inputu.
- Şifre inputu.
- Güvenlik bilgilendirme kutusu.
- `Giriş Yap` butonu.
- Footer: `© 2026 Klinik Risk Asistanı · TR / EN`

Rol seçimi UI’dan kaldırıldı. Rol, giriş yapan kullanıcının PostgreSQL `users` tablosundaki rolünden gelir.

### 21.2. Genel Bakış ekranı

Yeniden tasarlandı:

- Üst navigasyon.
- Hasta ID arama.
- Dil seçimi.
- Kullanıcı e-postası.
- Çıkış ikonu.
- 4 metrik kartı:
  - Toplam Hasta
  - Listelenen Hasta
  - Ham Klinik Veri Olan Hasta
  - Son Tahminler
- Hasta listesi.
- Sayfalama.
- Öncelikli inceleme paneli.

Yönetim label’i topbar’dan kaldırıldı; kullanıcı oradan rol değiştiremez.

Sonraki düzeltmeler:

- Toplam hasta kartındaki çeyrek daire bug’ı kaldırıldı.
- Son tahminler kartında yukarı ok ile “Bugün” badge çakışması düzeltildi.
- İkon hizalamaları düzeltildi.

### 21.3. Hasta arama

İstenilen davranış:

- Genel bakışta arama inputuna hasta ID yazıldıkça olası hastalar listelenir.
- Hasta detayına girince search box kaybolur.
- Hasta listesi 50 satırla sınırlı kalmaz; sayfalama ile diğer hastalara geçilir.

Bu yapı frontend ve backend’de sayfalı hasta endpointi ile desteklendi:

- `GET /patients/page`

### 21.4. Hasta detay ekranı

Yeni hasta detay ekranı `DESIGN.md` ve verilen tasarım referansına göre yeniden kurgulandı.

Ana bölümler:

1. Hasta başlığı:
   - Hasta ID
   - Anonim hasta kaydı
   - Son ziyaret
   - Klinik özeti yenile
   - Riski güncelle
   - Kayıt ekle

2. Üst bilgi kartları:
   - Yaş
   - Kan grubu
   - Son ziyaret
   - Veri durumu

3. Güncel klinik özet:
   - Tanı özeti
   - Laboratuvar özeti
   - Reçete kullanımı
   - Doktor dikkat noktaları

4. 365 günlük tahmini risk:
   - `I10`
   - `D50`
   - `E03`

5. Zaman çizelgesi:
   - DX/LAB/RX event’leri tarih sırasıyla gösterir.

6. Tahmin geçmişi:
   - Daha önce çalıştırılan tahminleri gösterir.

Hasta detay ekranı için backend timeline endpointi kullanıldı:

- `GET /patients/{patient_id}/timeline?limit=20`

## 22. Klinik Özet Paneli

Amaç:

- Doktorun hasta detayına girdiğinde tanı/lab/reçete geçmişini ayrı sayfalara gitmeden hızlı görmesi.

Endpoint:

- `GET /patients/{patient_id}/clinical-summary`

Özet üretim mantığı:

1. Önce PostgreSQL `events` tablosundaki ham eventler kullanılır.
2. Ham event yoksa `patient_features.features_json` üzerinden fallback özet üretilir.
3. Kaynak bilgisi `data_quality` içinde döner:
   - `raw_events`
   - `feature_fallback`
   - `mixed`

Yapılan önemli düzeltme:

- Tanı özeti sadece son 365 günle sınırlı kalmasın istendi.
- Bu nedenle tanı tarafında tüm geçmiş tanı sayısı/farklı tanı sayısı da gösterilecek şekilde servis güncellendi.
- Lab/reçete tarafı hâlâ son 365 gün ağırlıklı özetlenir.

Veri eksikliği yorumu:

- Eğer lab/reçete görünmüyorsa iki olası sebep vardır:
  1. O hasta için PostgreSQL `events` içinde ilgili LAB/RX kaydı yoktur.
  2. Kayıt vardır ama son 365 gün penceresine düşmüyordur.

Reçete tarafında yapılan UI değişikliği:

- Sadece “reçete grubu var/yok” göstermek yeterli görülmedi.
- Doktorun gerçek ilaç adını kolay okuyabilmesi için reçete kartlarında ilaç/reçete metni ve tarih gösterildi.

## 23. Dikkat Noktaları Paneli

`Doktor İçin Dikkat Noktaları` paneli tanı koymaz.

Görevi:

- Lab summary ve feature sinyallerinden kısa uyarı üretmek.
- Örneğin düşük hemoglobin, düşük ferritin, tiroid ilişkili tanı/ölçüm gibi sinyalleri doktorun dikkatine sunmak.
- Ham klinik kayıt yoksa “model özniteliklerinden üretildi” gibi veri kalitesi notu göstermek.

Bu panelin doğru yorumlanması:

- Klinik alarm sistemi değildir.
- Kesin tanı değildir.
- Doktora hızlı önceliklendirme/dikkat listesi sağlar.

## 24. Tahmin Geçmişi

Tahmin çalıştırıldığında sonuç PostgreSQL `predictions` tablosuna kaydedilir.

Kaydedilenler:

- `patient_id`
- `t0`
- `label`
- `raw_score`
- `calibrated_risk`
- `risk_band`
- `model_version`
- `top_features_json`
- `created_by`
- `created_at`

Böylece doktor aynı hastaya daha sonra tekrar baktığında önceki tahminleri görebilir.

## 25. Çalıştırma Komutları

Backend:

```powershell
cd C:\Users\esara\Downloads\bitirme_1
.\.venv\Scripts\Activate.ps1
$env:DATABASE_URL="postgresql://postgres:PAROLA@localhost:5432/clinical_assistant"
$env:MODEL_ARTIFACT_DIR="artifacts_full_r2_visit_dx_mt0_clinical_calibrated"
uvicorn apps.api.app.main:app --reload --port 8000
```

Frontend:

```powershell
cd C:\Users\esara\Downloads\bitirme_1\apps\web
$env:NEXT_PUBLIC_API_BASE_URL="http://127.0.0.1:8000"
npm run dev
```

Tarayıcı:

```text
http://localhost:3000
```

API sağlık kontrolü:

```text
http://127.0.0.1:8000/health
```

Port hatası olursa:

- `WinError 10013` veya port erişim hatası görülebilir.
- 8000 portunu başka süreç kullanıyor olabilir veya Windows izin sorunu olabilir.
- Alternatif port denenebilir:

```powershell
uvicorn apps.api.app.main:app --reload --port 8010
```

Bu durumda frontend API adresi de `http://127.0.0.1:8010` yapılmalıdır.

## 26. Test ve Doğrulama Durumu

Bu aktarım öncesinde doğrulananlar:

- Frontend TypeScript kontrolü önceki geliştirmede geçti:
  - `npx tsc --noEmit`
- Backend Python compile kontrolü önceki geliştirmede geçti:
  - `.venv\Scripts\python.exe -m compileall apps\api`
- PostgreSQL store üzerinden timeline ve clinical summary için smoke test daha önce geçti.
- Bu doküman hazırlanırken CSV/report metrikleri yeniden okundu.

Bu doküman oluşturulurken yapılan doğrulamalar:

- Ana rapor JSON’ları parse edildi.
- Klinik kalibrasyon `model_card.json` parse edildi.
- CSV satır/kolon sayıları doğrulandı.
- Multiple `t0` label dağılımları hesaplandı.
- Ex/Check-Up Anadata hasta sayıları tekrar hesaplandı.

## 27. Bilinen Teknik Borçlar

1. Production auth eksik:
   - Token hâlâ demo formatındadır.
   - JWT/session mimarisi eklenmelidir.

2. Eski frontend componentleri:
   - `DashboardLegacy` ve `PatientDetailLegacy` kullanılmıyor olabilir.
   - Risk almamak için tamamen silinmemiştir.
   - Temizlik yapılabilir.

3. Clinical summary kapsamı:
   - Tanı tüm geçmişe genişletildi.
   - Lab/reçete görünürlüğü ham import kapsamına ve pencereye bağlıdır.
   - Doktorun görmek istediği “tüm reçete geçmişi” için ayrı detay paneli veya timeline filtreleri eklenebilir.

4. Manual event overlay sınırlı:
   - Manuel eventler feature JSON’a overlay ile işlenir.
   - Tam yeniden feature extraction pipeline’ı çalıştırılmaz.
   - MVP için yeterli; üretim için hasta bazlı gerçek feature recompute servisi daha doğru olur.

5. Risk açıklama dili:
   - SHAP feature isimleri UI’da doktor diline çevrildi.
   - Yine de bazı feature’lar klinik olarak ters yönde görünebilir.
   - Bunlar nedensellik değil model korelasyonudur; UI’da bu açıkça anlatılmalıdır.

6. LLM entegrasyonu henüz yapılmadı:
   - Son konuşmada uzak GPU/RunPod/vLLM/Ollama fikri değerlendirildi.
   - Henüz backend endpointi veya UI chat paneli uygulanmadı.

## 28. LLM / Uzak GPU Gelecek Planı

Planlanan yaklaşım:

```text
Frontend
  -> FastAPI Backend
  -> PostgreSQL + XGBoost risk modeli
  -> LLM context builder
  -> Remote GPU LLM API
```

Önerilen servisler:

- RunPod Pod + vLLM: demo için hızlı ve stabil.
- RunPod Serverless: maliyet kontrollü ama cold start olabilir.
- Ollama: daha kolay MVP ama üretim için vLLM kadar uygun olmayabilir.

LLM’in görevi:

- Risk skorunu değiştirmek değil.
- Seçili hastanın klinik özetini doktor dilinde açıklamak.
- “Bu hastada neden E03 riski yüksek?” gibi sorulara hasta verisi üzerinden cevap vermek.
- Doktor notu taslağı üretmek.
- Serbest metni yapılandırılmış DX/LAB/RX event önerisine çevirmek.

Güvenlik kuralı:

- LLM’e tüm veritabanı gönderilmez.
- Sadece seçili hastanın gerekli, anonim ve sınırlı context’i gönderilir.
- Her LLM çağrısı audit log’a yazılmalıdır.
- LLM veri yazamaz; sadece önerir. Doktor onaylarsa event eklenir.

## 29. Projenin Şu Anki En İyi Modeli

En iyi final model hattı:

```text
Multiple t0
+ 365 gün history
+ 365 gün label horizon
+ 30/90/180/365 multi-window feature
+ ICD komorbidite feature
+ lab recency/trend/threshold feature
+ reçete süreklilik feature
+ XGBoost
+ NaN keep
+ missing indicators
+ SHAP top 150 feature/label
+ isotonic calibration
+ StratifiedGroupKFold değerlendirme
```

Final seçilmiş feature CV skorları:

| Label | AUROC mean | PR-AUC mean |
|---|---:|---:|
| `I10` | 0,747868 | 0,173266 |
| `D50` | 0,722765 | 0,113884 |
| `E03` | 0,716850 | 0,095816 |

Kalibrasyon holdout skorları:

| Label | Calibrated AUROC | Calibrated PR-AUC | Calibrated Brier | Calibrated ECE |
|---|---:|---:|---:|---:|
| `I10` | 0,749838 | 0,166080 | 0,037364 | 0,000000003 |
| `D50` | 0,736576 | 0,117509 | 0,034488 | 0,000000002 |
| `E03` | 0,712352 | 0,082956 | 0,021746 | 0,000000479 |

Bu skorlar bitirme projesi ve doktor asistanı MVP’si için savunulabilir seviyededir, ancak klinik kullanım/gerçek dağıtım için yeterli kabul edilmemelidir. Üretim seviyesinde prospektif validasyon, dış veri doğrulaması, model drift takibi, güvenlik ve klinik onay süreçleri gerekir.

## 30. Yeni Hesapta Devam İçin Önerilen Sıra

1. Repo açılır.
2. `.venv` aktif edilir.
3. PostgreSQL bağlantısı `DATABASE_URL` ile kurulur.
4. API `/health` kontrol edilir.
5. Frontend `npm run dev` ile açılır.
6. Login için `users` tablosunda doktor/admin olduğundan emin olunur.
7. Hasta listesi ve hasta detay ekranı kontrol edilir.
8. Bir hasta için:
   - Klinik özet
   - Risk kartları
   - Timeline
   - Tahmin geçmişi
   - Kayıt ekle/recompute/prediction akışı test edilir.
9. Sonra production auth veya LLM entegrasyonu gibi yeni geliştirmeye geçilir.

