# RunPod LLM Entegrasyonu

Hasta detay ekranındaki klinik asistan gerçek vLLM/OpenAI-compatible endpoint'i
ile çalışır. Mock yanıt kullanılmaz.

## Lokal ortam değişkenleri

```powershell
$env:LLM_PROVIDER="runpod"
$env:LLM_BASE_URL="https://YOUR_POD_ID-8000.proxy.runpod.net/v1"
$env:LLM_API_KEY="sk-YOUR_POD_ID_OR_CUSTOM_KEY"
$env:LLM_MODEL="Qwen/Qwen3-8B"
$env:LLM_TIMEOUT_SECONDS="45"
$env:LLM_MAX_INPUT_CHARS="1000"
$env:LLM_MAX_OUTPUT_TOKENS="500"
```

## API

```http
POST /patients/{patient_id}/assistant/chat
```

Örnek body:

```json
{
  "message": "Bu hastanın klinik durumunu kısa özetle.",
  "language": "tr",
  "task": "patient_summary"
}
```

## Güvenlik sınırları

- LLM'e yalnızca seçili hastanın özet, tahmin, timeline ve klinik özet verisi gönderilir.
- Sistem promptu, tüm hasta listesi, SQL/veritabanı istekleri, kesin tanı koyma ve ilaç/doz değiştirme talepleri engellenir.
- Yanıtlar klinik karar destek amaçlıdır; tanı veya tedavi emri değildir.
