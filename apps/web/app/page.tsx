"use client";

import { FormEvent, useEffect, useRef, useState } from "react";

type Lang = "tr" | "en";
type Role = "doctor" | "admin";
type View = "dashboard" | "patient" | "admin";
type EventType = "DX" | "LAB" | "RX";
type RiskBand = "low" | "medium" | "high";
type AssistantTask =
  | "patient_summary"
  | "risk_explanation"
  | "lab_summary"
  | "medication_summary"
  | "timeline_summary"
  | "missing_data"
  | "doctor_note";

type PatientSearchItem = {
  patient_id: string;
  display_label: string | null;
  last_seen_at: string | null;
  is_stale: boolean;
};

type PatientStats = {
  patients_in_panel: number;
  with_age: number;
  with_blood_type: number;
  with_imported_events: number;
};

type PatientPage = {
  items: PatientSearchItem[];
  total: number;
  limit: number;
  offset: number;
};

type PatientSummary = {
  patient_id: string;
  display_label: string | null;
  selected_t0: string;
  last_seen_at: string;
  age_years: number | null;
  blood_type: string | null;
  is_stale: boolean;
  latest_predictions: unknown[];
};

type ClinicalSummaryItem = {
  key: string;
  label_tr: string;
  label_en: string;
  value: string | number | boolean | null;
  unit: string | null;
  status: "info" | "normal" | "warning";
  detail_tr: string | null;
  detail_en: string | null;
};

type ClinicalSummaryResponse = {
  patient_id: string;
  anchor_time: string;
  window_days: number;
  data_quality: "raw_events" | "feature_fallback" | "mixed";
  generated_at: string;
  diagnosis_summary: ClinicalSummaryItem[];
  lab_summary: ClinicalSummaryItem[];
  medication_summary: ClinicalSummaryItem[];
  attention_items: ClinicalSummaryItem[];
};

type EventOut = {
  id: number;
  patient_id: string;
  event_time: string;
  event_type: EventType;
  code: string;
  value_num: number | null;
  value_text: string | null;
  unit: string | null;
  source: "imported" | "manual";
};

type TopFeature = {
  feature: string;
  direction: "increase" | "decrease" | "neutral";
  value: unknown;
  shap_value?: number | null;
};

type PredictionRisk = {
  label: string;
  description: string;
  raw_score: number;
  calibrated_risk: number;
  risk_band: RiskBand;
  top_features: TopFeature[];
};

type PredictionRunResponse = {
  patient_id: string;
  t0: string;
  model_version: string;
  risks: PredictionRisk[];
};

type PredictionHistoryItem = {
  id: number;
  patient_id: string;
  t0: string;
  label: string;
  raw_score: number;
  calibrated_risk: number;
  risk_band: RiskBand;
  model_version: string;
  top_features_json: TopFeature[];
  created_by: string;
  created_at: string;
};

type AssistantChatResponse = {
  patient_id: string;
  answer: string;
  blocked: boolean;
  sources: string[];
  generated_at: string;
};

type AssistantMessage = {
  role: "doctor" | "assistant";
  content: string;
  blocked?: boolean;
  sources?: string[];
};

type UserOut = {
  id: number;
  email: string;
  role: Role;
  is_active: boolean;
  created_at: string;
};

type AuditLogOut = {
  id: number;
  action: string;
  patient_id: string | null;
  entity_type: string;
  created_at: string;
};

type SelectOption = {
  code: string;
  tr: string;
  en: string;
  units?: string[];
};

const API_BASE_URL = process.env.NEXT_PUBLIC_API_BASE_URL || "http://127.0.0.1:8000";
const PATIENT_PAGE_SIZE = 50;
const LOGIN_COOLDOWN_FALLBACK_SECONDS = 60;

class ApiError extends Error {
  status: number;
  retryAfter: number | null;

  constructor(message: string, status: number, retryAfter: number | null = null) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.retryAfter = retryAfter;
  }
}

const dict = {
  tr: {
    app: "Klinik Risk Asistanı",
    subtitle: "Hasta kayıtlarını hızlı inceleme ve 365 günlük risk önceliklendirme ekranı",
    login: "Giriş",
    email: "E-posta",
    password: "Parola",
    demoLogin: "Demo ile giriş yap",
    dashboard: "Genel Bakış",
    admin: "Yönetim",
    search: "Hasta ara",
    searchAction: "Ara",
    run: "Riski Güncelle",
    recompute: "Klinik Özeti Yenile",
    addEvent: "Kayıt Ekle",
    recentPatients: "Hasta listesi",
    highQueue: "Öncelikli inceleme",
    selected: "Seçili hasta",
    stale: "Yeni manuel veri var. Riskleri yorumlamadan önce özellikleri yeniden hesaplayın.",
    calibrated: "365 günlük tahmini risk",
    raw: "Ham skor",
    updated: "Son güncelleme",
    topFeatures: "Riski etkileyen klinik sinyaller",
    increaseSignal: "riski artırıyor",
    decreaseSignal: "riski azaltıyor",
    neutralSignal: "nötr etki",
    noValue: "değer yok",
    timeline: "Zaman çizelgesi",
    history: "Tahmin geçmişi",
    users: "Kullanıcılar",
    model: "Model ve metrikler",
    thresholds: "Risk eşikleri",
    audit: "Audit log",
    save: "Kaydet",
    cancel: "Vazgeç",
    dx: "Tanı",
    lab: "Lab",
    rx: "Reçete",
    low: "Düşük",
    medium: "Orta",
    high: "Yüksek",
    doctor: "Doktor",
    adminRole: "Admin",
    loading: "Yükleniyor",
    emptyPatients: "Hasta bulunamadı.",
    emptyPrediction: "Henüz tahmin yok. Risk kartlarını görmek için tahmin çalıştır.",
    emptyTimeline: "Bu hasta için event kaydı henüz yok.",
    emptyHistory: "Tahmin geçmişi yok.",
    apiError: "Veriler yüklenemedi. Klinik veri servisinin çalıştığından emin ol.",
    manualData: "Manuel veri",
    modelVersion: "Model sürümü",
    active: "Aktif",
    inactive: "Pasif",
    code: "Kod",
    value: "Değer",
    note: "Not",
    unit: "Birim",
    patientOverview: "Hasta özeti",
    age: "Yaş",
    bloodType: "Kan grubu",
    recentVisit: "Son ziyaret",
    anonymousRecord: "Anonim kayıt",
    notAvailable: "Veri yok",
    riskAssessment: "Risk değerlendirmesi",
    relativeBand: "Göreli risk grubu",
    bandInfo: "Risk grubu, benzer hasta kayıtları içindeki sıralamaya göre hesaplanır.",
    clinicalData: "Klinik kayıtlar",
    privacy: "Anonim hasta verisi",
    currentClinicalSummary: "Güncel Klinik Özet",
    diagnosisSummary: "Tanı ve Komorbidite Özeti",
    labSummary: "Laboratuvar Özeti",
    medicationSummary: "Reçete Kullanımı",
    attentionSummary: "Doktor İçin Dikkat Noktaları",
    featureFallbackNotice: "Ham klinik kayıtlar aktarılmadığı için bu özet model özniteliklerinden üretildi.",
    mixedDataNotice: "Özet ham klinik kayıtlar ve model öznitelikleri birlikte kullanılarak üretildi.",
    summaryGenerated: "Özet zamanı",
    yes: "Var",
    no: "Yok",
  },
  en: {
    app: "Clinical Risk Assistant",
    subtitle: "Fast patient review and 365-day risk prioritization workspace",
    login: "Login",
    email: "Email",
    password: "Password",
    demoLogin: "Continue with demo",
    dashboard: "Overview",
    admin: "Admin",
    search: "Search patient",
    searchAction: "Search",
    run: "Update Risk",
    recompute: "Refresh Clinical Summary",
    addEvent: "Add Record",
    recentPatients: "Patient list",
    highQueue: "Priority review",
    selected: "Selected patient",
    stale: "New manual data exists. Recompute features before interpreting risks.",
    calibrated: "365-day estimated risk",
    raw: "Raw score",
    updated: "Last updated",
    topFeatures: "Clinical signals influencing risk",
    increaseSignal: "increases risk",
    decreaseSignal: "decreases risk",
    neutralSignal: "neutral effect",
    noValue: "no value",
    timeline: "Timeline",
    history: "Prediction history",
    users: "Users",
    model: "Model and metrics",
    thresholds: "Risk thresholds",
    audit: "Audit log",
    save: "Save",
    cancel: "Cancel",
    dx: "Diagnosis",
    lab: "Lab",
    rx: "Medication",
    low: "Low",
    medium: "Medium",
    high: "High",
    doctor: "Doctor",
    adminRole: "Admin",
    loading: "Loading",
    emptyPatients: "No patient found.",
    emptyPrediction: "No prediction yet. Run prediction to see risk cards.",
    emptyTimeline: "No event record exists for this patient yet.",
    emptyHistory: "No prediction history.",
    apiError: "Unable to load data. Make sure the clinical data service is running.",
    manualData: "Manual data",
    modelVersion: "Model version",
    active: "Active",
    inactive: "Inactive",
    code: "Code",
    value: "Value",
    note: "Note",
    unit: "Unit",
    patientOverview: "Patient summary",
    age: "Age",
    bloodType: "Blood type",
    recentVisit: "Recent visit",
    anonymousRecord: "Anonymous record",
    notAvailable: "Not available",
    riskAssessment: "Risk assessment",
    relativeBand: "Relative risk group",
    bandInfo: "The risk group is calculated from the patient's rank among similar records.",
    clinicalData: "Clinical records",
    privacy: "Anonymous patient data",
    currentClinicalSummary: "Current Clinical Summary",
    diagnosisSummary: "Diagnosis and Comorbidity Summary",
    labSummary: "Laboratory Summary",
    medicationSummary: "Medication Use",
    attentionSummary: "Attention Points for the Doctor",
    featureFallbackNotice: "Raw clinical records were not imported, so this summary was generated from model features.",
    mixedDataNotice: "This summary was generated from both raw clinical records and model features.",
    summaryGenerated: "Summary generated",
    yes: "Yes",
    no: "No",
  },
};

type Translations = typeof dict.tr;

const featureLabelMap: Record<string, { tr: string; en: string }> = {
  lab_EGFR_max_365d: {
    tr: "Son 365 günde en yüksek eGFR değeri",
    en: "Highest eGFR value in the last 365 days",
  },
  lab_EGFR_last_365d: {
    tr: "Son 365 gündeki en son eGFR değeri",
    en: "Most recent eGFR value in the last 365 days",
  },
  lab_EGFR_mean_365d: {
    tr: "Son 365 günde ortalama eGFR değeri",
    en: "Average eGFR value in the last 365 days",
  },
  lab_FERRITIN_low_lt30_any_365d: {
    tr: "Son 365 günde ferritin değerinin 30 altında görülmesi",
    en: "Ferritin below 30 observed in the last 365 days",
  },
  lab_HGB_min_365d: {
    tr: "Son 365 günde en düşük hemoglobin değeri",
    en: "Lowest hemoglobin value in the last 365 days",
  },
  lab_HGB_mean_365d: {
    tr: "Son 365 günde ortalama hemoglobin değeri",
    en: "Average hemoglobin value in the last 365 days",
  },
  lab_MCV_low_lt80_any_365d: {
    tr: "Son 365 günde MCV değerinin 80 altında görülmesi",
    en: "MCV below 80 observed in the last 365 days",
  },
  lab_TSH_max_365d: {
    tr: "Son 365 günde en yüksek TSH değeri",
    en: "Highest TSH value in the last 365 days",
  },
  lab_FT4_last_365d: {
    tr: "Son 365 gündeki en son FT4 değeri",
    en: "Most recent FT4 value in the last 365 days",
  },
  lab_GLU_FASTING_high_ge100_any_365d: {
    tr: "Son 365 günde açlık glukozunun 100 veya üstünde görülmesi",
    en: "Fasting glucose at or above 100 in the last 365 days",
  },
  lab_GLU_FASTING_min_365d: {
    tr: "Son 365 günde en düşük açlık glukoz değeri",
    en: "Lowest fasting glucose value in the last 365 days",
  },
  lab_GLU_FASTING_mean_365d: {
    tr: "Son 365 günde ortalama açlık glukoz değeri",
    en: "Average fasting glucose value in the last 365 days",
  },
  lab_CREATININE_min_365d: {
    tr: "Son 365 günde en düşük kreatinin değeri",
    en: "Lowest creatinine value in the last 365 days",
  },
  dx_count_30d: {
    tr: "Son 30 günde tanı kaydı sayısı",
    en: "Number of diagnosis records in the last 30 days",
  },
  dx_count_365d: {
    tr: "Son 365 günde tanı kaydı sayısı",
    en: "Number of diagnosis records in the last 365 days",
  },
  dx_unique_30d: {
    tr: "Son 30 günde farklı tanı kodu sayısı",
    en: "Number of distinct diagnosis codes in the last 30 days",
  },
  dx_unique_180d: {
    tr: "Son 180 günde farklı tanı kodu sayısı",
    en: "Number of distinct diagnosis codes in the last 180 days",
  },
  dx_unique_365d: {
    tr: "Son 365 günde farklı tanı kodu sayısı",
    en: "Number of distinct diagnosis codes in the last 365 days",
  },
  comorb_total_groups_365d: {
    tr: "Son 365 günde görülen komorbidite grubu sayısı",
    en: "Number of comorbidity groups observed in the last 365 days",
  },
  comorb_anemia_any_365d: {
    tr: "Son 365 günde anemi ilişkili tanı varlığı",
    en: "Presence of anemia-related diagnosis in the last 365 days",
  },
  comorb_thyroid_any_365d: {
    tr: "Son 365 günde tiroid ilişkili tanı varlığı",
    en: "Presence of thyroid-related diagnosis in the last 365 days",
  },
  rx_iron_days_since_last_365d: {
    tr: "Son demir ilacı kaydından bu yana geçen gün sayısı",
    en: "Days since the most recent iron medication record",
  },
  rx_thyroid_days_since_last_365d: {
    tr: "Son tiroid ilacı kaydından bu yana geçen gün sayısı",
    en: "Days since the most recent thyroid medication record",
  },
  rx_antihypertensive_active_months_365d: {
    tr: "Son 365 günde antihipertansif ilaç kullanılan aktif ay sayısı",
    en: "Active months with antihypertensive medication in the last 365 days",
  },
  rx_antihypertensive_days_since_last_365d: {
    tr: "Son antihipertansif ilaç kaydından bu yana geçen gün sayısı",
    en: "Days since the most recent antihypertensive medication record",
  },
};

const diagnosisOptions: SelectOption[] = [
  { code: "I10", tr: "I10 - Hipertansiyon", en: "I10 - Hypertension" },
  { code: "D50", tr: "D50 - Demir eksikliği anemisi", en: "D50 - Iron deficiency anemia" },
  { code: "E03", tr: "E03 - Hipotiroidi", en: "E03 - Hypothyroidism" },
  { code: "E10-E14", tr: "E10-E14 - Diyabet grubu", en: "E10-E14 - Diabetes group" },
  { code: "N18", tr: "N18 - Kronik böbrek hastalığı", en: "N18 - Chronic kidney disease" },
  { code: "E78", tr: "E78 - Lipid bozukluğu", en: "E78 - Lipid disorder" },
  { code: "I50", tr: "I50 - Kalp yetmezliği", en: "I50 - Heart failure" },
];

const labOptions: SelectOption[] = [
  { code: "HGB", tr: "Hemoglobin", en: "Hemoglobin", units: ["g/dL"] },
  { code: "MCV", tr: "MCV", en: "MCV", units: ["fL"] },
  { code: "RDW", tr: "RDW", en: "RDW", units: ["%"] },
  { code: "FERRITIN", tr: "Ferritin", en: "Ferritin", units: ["ng/mL", "µg/L"] },
  { code: "IRON", tr: "Serum demiri", en: "Serum iron", units: ["µg/dL"] },
  { code: "TSH", tr: "TSH", en: "TSH", units: ["mIU/L", "µIU/mL"] },
  { code: "FT4", tr: "Serbest T4", en: "Free T4", units: ["ng/dL", "pmol/L"] },
  { code: "EGFR", tr: "eGFR", en: "eGFR", units: ["mL/min/1.73m²"] },
  { code: "CREATININE", tr: "Kreatinin", en: "Creatinine", units: ["mg/dL"] },
  { code: "LDL", tr: "LDL kolesterol", en: "LDL cholesterol", units: ["mg/dL"] },
  { code: "TG", tr: "Trigliserid", en: "Triglyceride", units: ["mg/dL"] },
  { code: "CHOL", tr: "Total kolesterol", en: "Total cholesterol", units: ["mg/dL"] },
  { code: "GLU_FASTING", tr: "Açlık glukozu", en: "Fasting glucose", units: ["mg/dL"] },
];

const medicationOptions: SelectOption[] = [
  { code: "iron", tr: "Demir preparatı", en: "Iron medication" },
  { code: "thyroid", tr: "Tiroid ilacı", en: "Thyroid medication" },
  { code: "antihypertensive", tr: "Antihipertansif", en: "Antihypertensive" },
  { code: "statin", tr: "Statin", en: "Statin" },
  { code: "antidiabetic", tr: "Antidiyabetik", en: "Antidiabetic" },
  { code: "b12_folate", tr: "B12 / folat", en: "B12 / folate" },
  { code: "diuretic", tr: "Diüretik", en: "Diuretic" },
  { code: "antiplatelet", tr: "Antiplatelet", en: "Antiplatelet" },
];

const comorbidityLabelMap: Record<string, { tr: string; en: string }> = {
  diabetes: { tr: "diyabet", en: "diabetes" },
  thyroid: { tr: "tiroid hastalığı", en: "thyroid disease" },
  anemia: { tr: "anemi", en: "anemia" },
  ckd: { tr: "kronik böbrek hastalığı", en: "chronic kidney disease" },
  heart_failure: { tr: "kalp yetmezliği", en: "heart failure" },
  ischemic_heart: { tr: "iskemik kalp hastalığı", en: "ischemic heart disease" },
  stroke: { tr: "inme/serebrovasküler hastalık", en: "stroke/cerebrovascular disease" },
  lipid: { tr: "lipid bozukluğu", en: "lipid disorder" },
  obesity: { tr: "obezite", en: "obesity" },
  copd: { tr: "KOAH", en: "COPD" },
  malignancy: { tr: "malignite", en: "malignancy" },
  liver: { tr: "karaciğer hastalığı", en: "liver disease" },
  depression: { tr: "depresyon", en: "depression" },
};

const labGroupLabelMap: Record<string, { tr: string; en: string }> = {
  HGB: { tr: "hemoglobin", en: "hemoglobin" },
  HCT: { tr: "hematokrit", en: "hematocrit" },
  MCV: { tr: "MCV", en: "MCV" },
  RDW_CV: { tr: "RDW", en: "RDW" },
  FERRITIN: { tr: "ferritin", en: "ferritin" },
  IRON: { tr: "serum demiri", en: "serum iron" },
  TRANSFERRIN: { tr: "transferrin", en: "transferrin" },
  B12: { tr: "B12 vitamini", en: "vitamin B12" },
  TSH: { tr: "TSH", en: "TSH" },
  FT4: { tr: "serbest T4", en: "free T4" },
  FT3: { tr: "serbest T3", en: "free T3" },
  GLU_FASTING: { tr: "açlık glukozu", en: "fasting glucose" },
  CREATININE: { tr: "kreatinin", en: "creatinine" },
  EGFR: { tr: "eGFR", en: "eGFR" },
  TRIGLYCERIDE: { tr: "trigliserid", en: "triglyceride" },
  CHOL_TOTAL: { tr: "total kolesterol", en: "total cholesterol" },
  CHOL_HDL: { tr: "HDL kolesterol", en: "HDL cholesterol" },
  CHOL_LDL: { tr: "LDL kolesterol", en: "LDL cholesterol" },
};

const labThresholdLabelMap: Record<string, { tr: string; en: string }> = {
  HGB_low_lt12: { tr: "hemoglobin 12 altında", en: "hemoglobin below 12" },
  HGB_low_lt13: { tr: "hemoglobin 13 altında", en: "hemoglobin below 13" },
  MCV_low_lt80: { tr: "MCV 80 altında", en: "MCV below 80" },
  RDW_high_gt14_5: { tr: "RDW 14.5 üstünde", en: "RDW above 14.5" },
  FERRITIN_low_lt30: { tr: "ferritin 30 altında", en: "ferritin below 30" },
  IRON_low_lt60: { tr: "serum demiri 60 altında", en: "serum iron below 60" },
  TSH_low_lt0_4: { tr: "TSH 0.4 altında", en: "TSH below 0.4" },
  TSH_high_gt4: { tr: "TSH 4 üstünde", en: "TSH above 4" },
  TSH_high_gt10: { tr: "TSH 10 üstünde", en: "TSH above 10" },
  FT4_low: { tr: "serbest T4 düşük", en: "low free T4" },
  FT4_high: { tr: "serbest T4 yüksek", en: "high free T4" },
  EGFR_low_lt60: { tr: "eGFR 60 altında", en: "eGFR below 60" },
  LDL_high_ge130: { tr: "LDL 130 veya üstünde", en: "LDL at or above 130" },
  TG_high_ge150: { tr: "trigliserid 150 veya üstünde", en: "triglyceride at or above 150" },
  CHOL_high_ge200: { tr: "total kolesterol 200 veya üstünde", en: "total cholesterol at or above 200" },
  GLU_FASTING_high_ge100: { tr: "açlık glukozu 100 veya üstünde", en: "fasting glucose at or above 100" },
  GLU_FASTING_diabetes_ge126: { tr: "açlık glukozu 126 veya üstünde", en: "fasting glucose at or above 126" },
};

const medicationLabelMap: Record<string, { tr: string; en: string }> = {
  iron: { tr: "demir ilacı", en: "iron medication" },
  thyroid: { tr: "tiroid ilacı", en: "thyroid medication" },
  antihypertensive: { tr: "antihipertansif ilaç", en: "antihypertensive medication" },
  statin: { tr: "statin", en: "statin" },
  antidiabetic: { tr: "antidiyabetik ilaç", en: "antidiabetic medication" },
  b12_folate: { tr: "B12/folat", en: "B12/folate" },
  diuretic: { tr: "diüretik", en: "diuretic" },
  antiplatelet: { tr: "antiplatelet", en: "antiplatelet" },
};

async function apiFetch<T>(path: string, options?: RequestInit): Promise<T> {
  const response = await fetch(`${API_BASE_URL}${path}`, {
    ...options,
    headers: {
      "Content-Type": "application/json",
      ...(options?.headers || {}),
    },
  });
  if (!response.ok) {
    const text = await response.text();
    let message = text || response.statusText;
    let retryAfter: number | null = null;
    try {
      const payload = JSON.parse(text) as { detail?: string | { message?: string; retry_after?: number } };
      if (typeof payload.detail === "string") {
        message = payload.detail;
      } else if (payload.detail) {
        message = payload.detail.message || message;
        retryAfter = typeof payload.detail.retry_after === "number" ? payload.detail.retry_after : null;
      }
    } catch {
      retryAfter = null;
    }
    const retryAfterHeader = Number(response.headers.get("Retry-After"));
    if (Number.isFinite(retryAfterHeader) && retryAfterHeader > 0) {
      retryAfter = retryAfterHeader;
    }
    throw new ApiError(message, response.status, retryAfter);
  }
  return response.json() as Promise<T>;
}

function formatDate(value: string | null | undefined, lang: Lang, options?: { dateOnly?: boolean }) {
  if (!value) return "-";
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return value;
  if (options?.dateOnly) {
    return date.toLocaleDateString(lang === "tr" ? "tr-TR" : "en-US");
  }
  return date.toLocaleString(lang === "tr" ? "tr-TR" : "en-US");
}

function riskPercent(value: number) {
  return `${(value * 100).toFixed(1)}%`;
}

function formatCount(value: number | null | undefined, lang: Lang) {
  return (value ?? 0).toLocaleString(lang === "tr" ? "tr-TR" : "en-US");
}

function windowPhrase(windowCode: string, lang: Lang) {
  const days = windowCode.replace("d", "");
  return lang === "tr" ? `Son ${days} günde` : `In the last ${days} days`;
}

function featureWindow(featureName: string) {
  return featureName.match(/_(30d|90d|180d|365d)$/)?.[1] ?? "";
}

function labelFromMap(map: Record<string, { tr: string; en: string }>, key: string, lang: Lang) {
  return map[key]?.[lang] ?? key.replaceAll("_", " ");
}

function humanizeFeatureName(featureName: string, lang: Lang) {
  const mapped = featureLabelMap[featureName];
  if (mapped) return mapped[lang];

  const windowCode = featureWindow(featureName);
  const windowText = windowCode ? windowPhrase(windowCode, lang) : "";

  const dxMatch = featureName.match(/^dx_(count|unique)_(30d|90d|180d|365d)$/);
  if (dxMatch) {
    const phrase = windowPhrase(dxMatch[2], lang);
    if (dxMatch[1] === "count") return lang === "tr" ? `${phrase} tanı kaydı sayısı` : `${phrase} diagnosis record count`;
    return lang === "tr" ? `${phrase} farklı tanı kodu sayısı` : `${phrase} distinct diagnosis code count`;
  }

  const comorbMatch = featureName.match(/^comorb_(.+)_(any|count)_(30d|90d|180d|365d)$/);
  if (comorbMatch) {
    const [, group, metric, window] = comorbMatch;
    const groupLabel = labelFromMap(comorbidityLabelMap, group, lang);
    const phrase = windowPhrase(window, lang);
    if (metric === "any") {
      return lang === "tr" ? `${phrase} ${groupLabel} ilişkili tanı varlığı` : `${phrase} presence of ${groupLabel}-related diagnosis`;
    }
    return lang === "tr" ? `${phrase} ${groupLabel} ilişkili tanı sayısı` : `${phrase} ${groupLabel}-related diagnosis count`;
  }

  const rxMatch = featureName.match(/^rx_(.+)_(any|count|active_months|days_since_last)_(30d|90d|180d|365d)$/);
  if (rxMatch) {
    const [, group, metric, window] = rxMatch;
    const medicationLabel = labelFromMap(medicationLabelMap, group, lang);
    const phrase = windowPhrase(window, lang);
    if (metric === "any") return lang === "tr" ? `${phrase} ${medicationLabel} reçete varlığı` : `${phrase} ${medicationLabel} prescription presence`;
    if (metric === "count") return lang === "tr" ? `${phrase} ${medicationLabel} reçete sayısı` : `${phrase} ${medicationLabel} prescription count`;
    if (metric === "active_months") return lang === "tr" ? `${phrase} ${medicationLabel} kullanılan aktif ay sayısı` : `${phrase} active months with ${medicationLabel}`;
    return lang === "tr" ? `${medicationLabel} son reçetesinden bu yana geçen gün sayısı` : `Days since most recent ${medicationLabel} prescription`;
  }

  const labThresholdMatch = featureName.match(/^lab_(.+)_(any|last)_(30d|90d|180d|365d)$/);
  if (labThresholdMatch && labThresholdLabelMap[labThresholdMatch[1]]) {
    const [, flagName, metric, window] = labThresholdMatch;
    const flagLabel = labThresholdLabelMap[flagName][lang];
    const phrase = windowPhrase(window, lang);
    if (metric === "any") return lang === "tr" ? `${phrase} ${flagLabel} görüldü mü` : `${phrase} whether ${flagLabel} was observed`;
    return lang === "tr" ? `${phrase} son ölçümde ${flagLabel}` : `${phrase} whether the latest result shows ${flagLabel}`;
  }

  const labMetricMatch = featureName.match(/^lab_(.+)_(n|last|mean|min|max|std)_(30d|90d|180d|365d)$/);
  if (labMetricMatch) {
    const [, group, metric, window] = labMetricMatch;
    const labLabel = labelFromMap(labGroupLabelMap, group, lang);
    const phrase = windowPhrase(window, lang);
    const metricLabel = {
      tr: { n: "ölçüm sayısı", last: "son değer", mean: "ortalama değer", min: "en düşük değer", max: "en yüksek değer", std: "değişkenlik" },
      en: { n: "measurement count", last: "latest value", mean: "average value", min: "lowest value", max: "highest value", std: "variability" },
    }[lang][metric as "n" | "last" | "mean" | "min" | "max" | "std"];
    return lang === "tr" ? `${phrase} ${labLabel} ${metricLabel}` : `${phrase} ${labLabel} ${metricLabel}`;
  }

  const labTrendMatch = featureName.match(/^lab_(.+)_(days_since_last|delta_last_prev|slope_per_day)_(30d|90d|180d|365d)$/);
  if (labTrendMatch) {
    const [, group, metric, window] = labTrendMatch;
    const labLabel = labelFromMap(labGroupLabelMap, group, lang);
    const phrase = windowPhrase(window, lang);
    if (metric === "days_since_last") return lang === "tr" ? `${labLabel} son ölçümünden bu yana geçen gün sayısı` : `Days since most recent ${labLabel} measurement`;
    if (metric === "delta_last_prev") return lang === "tr" ? `${phrase} ${labLabel} son değer ile önceki değer farkı` : `${phrase} ${labLabel} latest-minus-previous change`;
    return lang === "tr" ? `${phrase} ${labLabel} günlük değişim eğilimi` : `${phrase} ${labLabel} daily trend`;
  }

  if (featureName.startsWith("lab_")) {
    const testName = featureName.replace(/^lab_/, "").replace(/_(30d|90d|180d|365d)$/, "").replaceAll("_", " ");
    return lang === "tr" ? `${windowText} lab ölçümü: ${testName}`.trim() : `${windowText} lab measurement: ${testName}`.trim();
  }
  if (featureName.startsWith("dx_")) {
    const name = featureName.replace(/^dx_/, "").replace(/_(30d|90d|180d|365d)$/, "").replaceAll("_", " ");
    return lang === "tr" ? `${windowText} tanı özeti: ${name}`.trim() : `${windowText} diagnosis summary: ${name}`.trim();
  }
  if (featureName.startsWith("rx_")) {
    const name = featureName.replace(/^rx_/, "").replace(/_(30d|90d|180d|365d)$/, "").replaceAll("_", " ");
    return lang === "tr" ? `${windowText} ilaç özeti: ${name}`.trim() : `${windowText} medication summary: ${name}`.trim();
  }
  if (featureName.startsWith("comorb_")) {
    const name = featureName.replace(/^comorb_/, "").replace(/_(30d|90d|180d|365d)$/, "").replaceAll("_", " ");
    return lang === "tr" ? `${windowText} komorbidite özeti: ${name}`.trim() : `${windowText} comorbidity summary: ${name}`.trim();
  }
  return featureName.replaceAll("_", " ");
}

function isBooleanFeature(featureName: string) {
  if (/^comorb_.+_any_(30d|90d|180d|365d)$/.test(featureName)) return true;
  if (/^rx_.+_any_(30d|90d|180d|365d)$/.test(featureName)) return true;
  const labThresholdMatch = featureName.match(/^lab_(.+)_(any|last)_(30d|90d|180d|365d)$/);
  return Boolean(labThresholdMatch && labThresholdLabelMap[labThresholdMatch[1]]);
}

function formatFeatureValue(featureName: string, value: unknown, lang: Lang, t: Translations) {
  if (value === null || value === undefined || value === "" || value === "missing") {
    return t.noValue;
  }
  if (isBooleanFeature(featureName) && (value === 1 || value === "1" || value === true || value === "yes")) {
    return lang === "tr" ? "var" : "yes";
  }
  if (isBooleanFeature(featureName) && (value === 0 || value === "0" || value === false || value === "no")) {
    return lang === "tr" ? "yok" : "no";
  }
  if (typeof value === "number") {
    return Number.isInteger(value) ? String(value) : value.toFixed(2);
  }
  return String(value);
}

function signalDirectionText(direction: TopFeature["direction"], t: Translations) {
  if (direction === "increase") return t.increaseSignal;
  if (direction === "decrease") return t.decreaseSignal;
  return t.neutralSignal;
}

function HeartPulseIcon() {
  return (
    <svg viewBox="0 0 24 24" aria-hidden="true" className="login-icon-svg">
      <path d="M19.1 4.9a5.2 5.2 0 0 0-7.1.28A5.2 5.2 0 0 0 4.9 4.9a5.45 5.45 0 0 0 0 7.72L12 19.72l7.1-7.1a5.45 5.45 0 0 0 0-7.72Z" />
      <path d="M3.7 11.2h4.1l1.5-2.5 2.4 5.5 1.8-3h6.8" />
    </svg>
  );
}

function MailIcon() {
  return (
    <svg viewBox="0 0 24 24" aria-hidden="true" className="field-icon">
      <path d="M4.5 6.5h15v11h-15z" />
      <path d="m5 7 7 5.4L19 7" />
    </svg>
  );
}

function LockIcon() {
  return (
    <svg viewBox="0 0 24 24" aria-hidden="true" className="field-icon">
      <path d="M7 10.5h10v8H7z" />
      <path d="M9 10.5V8a3 3 0 0 1 6 0v2.5" />
      <path d="M12 14v1.8" />
    </svg>
  );
}

function EyeOffIcon() {
  return (
    <svg viewBox="0 0 24 24" aria-hidden="true" className="field-icon">
      <path d="m4 4 16 16" />
      <path d="M9.9 9.9a3 3 0 0 0 4.2 4.2" />
      <path d="M7.2 7.7C5.6 8.7 4.3 10.2 3 12c2.3 3.3 5.3 5 9 5 1.5 0 2.9-.3 4.1-.9" />
      <path d="M10.7 5.1c.4-.1.9-.1 1.3-.1 3.7 0 6.7 1.7 9 5-.6.9-1.3 1.7-2 2.4" />
    </svg>
  );
}

function ShieldIcon() {
  return (
    <svg viewBox="0 0 24 24" aria-hidden="true" className="notice-icon">
      <path d="M12 3.8 18 6v4.5c0 3.8-2.4 7.2-6 8.7-3.6-1.5-6-4.9-6-8.7V6z" />
      <path d="m9.5 12 1.6 1.6 3.4-4" />
    </svg>
  );
}

function SearchIcon() {
  return (
    <svg viewBox="0 0 24 24" aria-hidden="true" className="app-icon">
      <path d="m20 20-4.6-4.6" />
      <circle cx="11" cy="11" r="6.5" />
    </svg>
  );
}

function UserCircleIcon() {
  return (
    <svg viewBox="0 0 24 24" aria-hidden="true" className="app-icon">
      <circle cx="12" cy="12" r="9" />
      <circle cx="12" cy="9.4" r="2.7" />
      <path d="M7.2 18a5.2 5.2 0 0 1 9.6 0" />
    </svg>
  );
}

function LogoutIcon() {
  return (
    <svg viewBox="0 0 24 24" aria-hidden="true" className="app-icon">
      <path d="M14 5h4v14h-4" />
      <path d="M10 8 6 12l4 4" />
      <path d="M6 12h10" />
    </svg>
  );
}

function PlusIcon() {
  return (
    <svg viewBox="0 0 24 24" aria-hidden="true" className="app-icon">
      <path d="M12 5v14" />
      <path d="M5 12h14" />
    </svg>
  );
}

function UsersIcon() {
  return (
    <svg viewBox="0 0 24 24" aria-hidden="true" className="metric-svg">
      <circle cx="9" cy="9" r="3" />
      <path d="M3.8 18a5.2 5.2 0 0 1 10.4 0" />
      <circle cx="17" cy="10" r="2.4" />
      <path d="M15.5 17.5a4.2 4.2 0 0 1 4.7.5" />
    </svg>
  );
}

function TrendIcon() {
  return (
    <svg viewBox="0 0 24 24" aria-hidden="true" className="metric-svg">
      <path d="M4 16 9 11l3 3 7-7" />
      <path d="M15 7h4v4" />
    </svg>
  );
}

function FilterIcon() {
  return (
    <svg viewBox="0 0 24 24" aria-hidden="true" className="app-icon">
      <path d="M4 7h16" />
      <path d="M7 12h10" />
      <path d="M10 17h4" />
    </svg>
  );
}

function ChevronRightIcon() {
  return (
    <svg viewBox="0 0 24 24" aria-hidden="true" className="button-chevron">
      <path d="m9 6 6 6-6 6" />
    </svg>
  );
}

function WarningIcon() {
  return (
    <svg viewBox="0 0 24 24" aria-hidden="true" className="warning-icon">
      <path d="M12 3 21 20H3z" />
      <path d="M12 9v5" />
      <path d="M12 17.5h.01" />
    </svg>
  );
}

function CalendarIcon() {
  return (
    <svg viewBox="0 0 24 24" aria-hidden="true" className="detail-icon-svg">
      <rect x="5" y="5" width="14" height="15" rx="2" />
      <path d="M8 3v4" />
      <path d="M16 3v4" />
      <path d="M5 10h14" />
    </svg>
  );
}

function BloodIcon() {
  return (
    <svg viewBox="0 0 24 24" aria-hidden="true" className="detail-icon-svg">
      <path d="M12 3s6 6.2 6 10.4a6 6 0 0 1-12 0C6 9.2 12 3 12 3z" />
      <path d="M12 10v5" />
      <path d="M9.5 12.5h5" />
    </svg>
  );
}

function RefreshIcon() {
  return (
    <svg viewBox="0 0 24 24" aria-hidden="true" className="detail-icon-svg">
      <path d="M20 12a8 8 0 0 1-14.2 5" />
      <path d="M4 12a8 8 0 0 1 14.2-5" />
      <path d="M18 3v4h-4" />
      <path d="M6 21v-4h4" />
    </svg>
  );
}

function ClipboardIcon() {
  return (
    <svg viewBox="0 0 24 24" aria-hidden="true" className="section-icon-svg">
      <path d="M8 4h8l1 2h2v15H5V6h2z" />
      <path d="M9 4v3h6V4" />
      <path d="M9 12h6" />
      <path d="M9 16h4" />
    </svg>
  );
}

function FlaskIcon() {
  return (
    <svg viewBox="0 0 24 24" aria-hidden="true" className="timeline-icon-svg">
      <path d="M9 3h6" />
      <path d="M10 3v6l-4.4 8.4A2.4 2.4 0 0 0 7.7 21h8.6a2.4 2.4 0 0 0 2.1-3.6L14 9V3" />
      <path d="M8 16h8" />
    </svg>
  );
}

function RxIcon() {
  return (
    <svg viewBox="0 0 24 24" aria-hidden="true" className="timeline-icon-svg">
      <path d="M8 4h8l1 2h2v15H5V6h2z" />
      <path d="M9 13h6" />
      <path d="M12 10v6" />
    </svg>
  );
}

function DiagnosisIcon() {
  return (
    <svg viewBox="0 0 24 24" aria-hidden="true" className="timeline-icon-svg">
      <path d="M12 5v14" />
      <path d="M5 12h14" />
      <circle cx="12" cy="12" r="8" />
    </svg>
  );
}

function ChartBarsIcon() {
  return (
    <svg viewBox="0 0 24 24" aria-hidden="true" className="section-icon-svg">
      <path d="M5 19V9" />
      <path d="M12 19V5" />
      <path d="M19 19v-7" />
    </svg>
  );
}

export default function Page() {
  const [lang, setLang] = useState<Lang>("tr");
  const [role, setRole] = useState<Role>("doctor");
  const [userEmail, setUserEmail] = useState("");
  const [view, setView] = useState<View>("dashboard");
  const [loggedIn, setLoggedIn] = useState(false);
  const [email, setEmail] = useState("doctor@example.edu");
  const [password, setPassword] = useState("demo");
  const [showPassword, setShowPassword] = useState(false);
  const [query, setQuery] = useState("ANON");
  const [searchFocused, setSearchFocused] = useState(false);
  const [patients, setPatients] = useState<PatientSearchItem[]>([]);
  const [patientStats, setPatientStats] = useState<PatientStats | null>(null);
  const [patientOffset, setPatientOffset] = useState(0);
  const [patientTotal, setPatientTotal] = useState(0);
  const [selectedPatientId, setSelectedPatientId] = useState<string | null>(null);
  const [summary, setSummary] = useState<PatientSummary | null>(null);
  const [clinicalSummary, setClinicalSummary] = useState<ClinicalSummaryResponse | null>(null);
  const [prediction, setPrediction] = useState<PredictionRunResponse | null>(null);
  const [timeline, setTimeline] = useState<EventOut[]>([]);
  const [history, setHistory] = useState<PredictionHistoryItem[]>([]);
  const [users, setUsers] = useState<UserOut[]>([]);
  const [audits, setAudits] = useState<AuditLogOut[]>([]);
  const [modelInfo, setModelInfo] = useState<Record<string, unknown> | null>(null);
  const [thresholds, setThresholds] = useState<Record<string, Record<string, number>>>({});
  const [modalOpen, setModalOpen] = useState(false);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [loginCooldownSeconds, setLoginCooldownSeconds] = useState(0);
  const searchInputRef = useRef<HTMLInputElement>(null);
  const t = dict[lang];

  async function runWithErrorBoundary(task: () => Promise<void>) {
    try {
      setLoading(true);
      setError(null);
      await task();
    } catch {
      setError(t.apiError);
    } finally {
      setLoading(false);
    }
  }

  async function login(event: FormEvent) {
    event.preventDefault();
    if (loginCooldownSeconds > 0) return;
    try {
      setLoading(true);
      setError(null);
      const response = await apiFetch<{ role: Role; email: string }>("/auth/login", {
        method: "POST",
        body: JSON.stringify({ email, password }),
      });
      setLoginCooldownSeconds(0);
      setRole(response.role);
      setUserEmail(response.email);
      setLoggedIn(true);
      setView("dashboard");
      await loadPatientPage(query, 0);
      void loadPatientStats().catch(() => setPatientStats(null));
    } catch (caught) {
      if (caught instanceof ApiError) {
        if (caught.status === 429) {
          const seconds = Math.max(
            1,
            Math.ceil(caught.retryAfter ?? LOGIN_COOLDOWN_FALLBACK_SECONDS),
          );
          setLoginCooldownSeconds(seconds);
          setError(
            lang === "tr"
              ? `Çok fazla hatalı giriş denemesi. ${seconds} saniye sonra tekrar deneyin.`
              : `Too many failed login attempts. Try again in ${seconds} seconds.`,
          );
          return;
        }
        setError(caught.message || t.apiError);
        return;
      }
      setError(t.apiError);
    } finally {
      setLoading(false);
    }
  }

  async function loadPatientPage(nextQuery = query, nextOffset = 0) {
    const page = await apiFetch<PatientPage>(`/patients/page?query=${encodeURIComponent(nextQuery)}&limit=${PATIENT_PAGE_SIZE}&offset=${nextOffset}`);
    setPatients(page.items);
    setPatientTotal(page.total);
    setPatientOffset(page.offset);
    if (page.items.length === 0) {
      setSelectedPatientId(null);
      setSummary(null);
      setClinicalSummary(null);
      setTimeline([]);
      setHistory([]);
      setPrediction(null);
    }
  }

  async function loadPatientStats() {
    setPatientStats(await apiFetch<PatientStats>("/patients/stats/summary"));
  }

  async function selectPatient(patientId: string) {
    setSelectedPatientId(patientId);
    const [nextSummary, nextClinicalSummary, nextTimeline, nextHistory] = await Promise.all([
      apiFetch<PatientSummary>(`/patients/${patientId}/summary`),
      apiFetch<ClinicalSummaryResponse>(`/patients/${patientId}/clinical-summary`),
      apiFetch<EventOut[]>(`/patients/${patientId}/timeline?limit=20`),
      apiFetch<PredictionHistoryItem[]>(`/patients/${patientId}/predictions`),
    ]);
    setSummary(nextSummary);
    setClinicalSummary(nextClinicalSummary);
    setTimeline(nextTimeline);
    setHistory(nextHistory);
    setPrediction(null);
  }

  async function searchPatients(event?: FormEvent) {
    event?.preventDefault();
    await runWithErrorBoundary(() => loadPatientPage(query, 0));
  }

  async function openPatient(patientId: string) {
    setSearchFocused(false);
    await selectPatient(patientId);
    setView("patient");
  }

  async function previousPatientPage() {
    await runWithErrorBoundary(() => loadPatientPage(query, Math.max(0, patientOffset - PATIENT_PAGE_SIZE)));
  }

  async function nextPatientPage() {
    await runWithErrorBoundary(() => loadPatientPage(query, patientOffset + PATIENT_PAGE_SIZE));
  }

  function logout() {
    setLoggedIn(false);
    setView("dashboard");
    setSelectedPatientId(null);
    setSummary(null);
    setClinicalSummary(null);
    setPrediction(null);
    setTimeline([]);
    setHistory([]);
    setSearchFocused(false);
  }

  function startNewAnalysis() {
    setView("dashboard");
    setSearchFocused(true);
    window.setTimeout(() => searchInputRef.current?.focus(), 0);
  }

  async function runPrediction() {
    if (!selectedPatientId) return;
    await runWithErrorBoundary(async () => {
      const response = await apiFetch<PredictionRunResponse>("/predictions/run", {
        method: "POST",
        body: JSON.stringify({ patient_id: selectedPatientId }),
      });
      setPrediction(response);
      await selectPatient(selectedPatientId);
      setPrediction(response);
    });
  }

  async function recomputeFeatures() {
    if (!selectedPatientId) return;
    await runWithErrorBoundary(async () => {
      await apiFetch(`/patients/${selectedPatientId}/recompute-features`, { method: "POST" });
      await selectPatient(selectedPatientId);
    });
  }

  async function addEvent(payload: {
    event_time: string;
    event_type: EventType;
    code: string;
    value_num: number | null;
    value_text: string | null;
    unit: string | null;
  }) {
    if (!selectedPatientId) return;
    await runWithErrorBoundary(async () => {
      await apiFetch(`/patients/${selectedPatientId}/events`, {
        method: "POST",
        body: JSON.stringify(payload),
      });
      setModalOpen(false);
      await selectPatient(selectedPatientId);
    });
  }

  async function loadAdmin() {
    await runWithErrorBoundary(async () => {
      const [nextUsers, nextModelInfo, nextThresholds, nextAudits] = await Promise.all([
        apiFetch<UserOut[]>("/admin/users"),
        apiFetch<Record<string, unknown>>("/admin/model-versions"),
        apiFetch<Record<string, Record<string, number>>>("/admin/risk-thresholds"),
        apiFetch<AuditLogOut[]>("/admin/audit-logs"),
      ]);
      setUsers(nextUsers);
      setModelInfo(nextModelInfo);
      setThresholds(nextThresholds);
      setAudits(nextAudits);
    });
  }

  useEffect(() => {
    if (loggedIn && view === "admin" && role === "admin") {
      void loadAdmin();
    }
  }, [loggedIn, view, role]);

  useEffect(() => {
    if (!loggedIn || view !== "dashboard") return;
    const timer = window.setTimeout(() => {
      void runWithErrorBoundary(() => loadPatientPage(query, 0));
    }, 300);
    return () => window.clearTimeout(timer);
  }, [query, loggedIn, view]);

  useEffect(() => {
    if (loginCooldownSeconds <= 0) return;
    const timer = window.setInterval(() => {
      setLoginCooldownSeconds((seconds) => Math.max(0, seconds - 1));
    }, 1000);
    return () => window.clearInterval(timer);
  }, [loginCooldownSeconds]);

  if (!loggedIn) {
    const loginTitle = lang === "tr" ? "Klinik Risk Asistanı" : "Clinical Risk Assistant";
    const loginSubtitle = lang === "tr" ? "Doktor Karar Destek Sistemi" : "Doctor Decision Support System";
    const emailLabel = lang === "tr" ? "E-Posta Adresi" : "Email Address";
    const passwordLabel = lang === "tr" ? "Şifre" : "Password";
    const forgotPassword = lang === "tr" ? "Şifremi Unuttum" : "Forgot Password";
    const securityNotice = lang === "tr"
      ? "Bu sistem uçtan uca şifrelenmiş medikal veri protokolleri ile korunmaktadır."
      : "This system is protected with end-to-end encrypted medical data protocols.";
    const loginButton = lang === "tr" ? "Giriş Yap" : "Sign In";
    const isLoginLocked = loginCooldownSeconds > 0;
    const cooldownNotice = lang === "tr"
      ? `Güvenlik nedeniyle giriş geçici olarak kilitlendi. ${loginCooldownSeconds} saniye sonra tekrar deneyin.`
      : `Login is temporarily locked for security. Try again in ${loginCooldownSeconds} seconds.`;
    return (
      <main className="login-shell">
        <section className="login-panel">
          <div className="login-brand-icon">
            <HeartPulseIcon />
          </div>
          <div className="login-heading">
            <h1>{loginTitle}</h1>
            <p>{loginSubtitle}</p>
          </div>
          <form className="login-card" onSubmit={login}>
            <label className="login-field">
              <span>{emailLabel}</span>
              <div className="input-with-icon">
                <MailIcon />
                <input
                  value={email}
                  onChange={(event) => {
                    setEmail(event.target.value);
                    setLoginCooldownSeconds(0);
                    setError(null);
                  }}
                  placeholder="dr.isim@hastane.com"
                  autoComplete="email"
                />
              </div>
            </label>
            <label className="login-field">
              <span className="login-label-row">
                <span>{passwordLabel}</span>
                <button type="button" className="forgot-link">{forgotPassword}</button>
              </span>
              <div className="input-with-icon">
                <LockIcon />
                <input
                  value={password}
                  onChange={(event) => {
                    setPassword(event.target.value);
                    if (!isLoginLocked) setError(null);
                  }}
                  type={showPassword ? "text" : "password"}
                  autoComplete="current-password"
                />
                <button
                  type="button"
                  className="icon-button"
                  onClick={() => setShowPassword((value) => !value)}
                  aria-label={showPassword ? "Hide password" : "Show password"}
                >
                  <EyeOffIcon />
                </button>
              </div>
            </label>
            <div className="security-notice">
              <ShieldIcon />
              <span>{securityNotice}</span>
            </div>
            {error && <div className="alert">{error}</div>}
            {isLoginLocked && <div className="cooldown-alert">{cooldownNotice}</div>}
            <button className="primary login-submit" disabled={loading || isLoginLocked}>
              {loading ? t.loading : isLoginLocked ? `${loginCooldownSeconds}s` : loginButton}
            </button>
          </form>
          <footer className="login-footer">
            <span>© 2026 Klinik Risk Asistanı</span>
            <span className="footer-dot" aria-hidden="true">•</span>
            <button type="button" className={lang === "tr" ? "active" : ""} onClick={() => setLang("tr")}>TR</button>
            <span>/</span>
            <button type="button" className={lang === "en" ? "active" : ""} onClick={() => setLang("en")}>EN</button>
          </footer>
        </section>
      </main>
    );
  }

  return (
    <div className="app-shell">
      <main className="main">
        <header className="topbar app-topbar">
          <div className="topbar-left">
            <button type="button" className="topbar-brand" onClick={() => setView("dashboard")}>
              Klinik Risk Asistanı
            </button>
            <button type="button" className={`topbar-tab ${view === "dashboard" ? "active" : ""}`} onClick={() => setView("dashboard")}>
              {t.dashboard}
            </button>
          </div>
          {view === "dashboard" && (
            <div className="search-box topbar-search">
              <form className="search-form" onSubmit={searchPatients}>
                <SearchIcon />
                <input
                  ref={searchInputRef}
                  value={query}
                  onChange={(event) => {
                    setQuery(event.target.value);
                    setSearchFocused(true);
                  }}
                  onFocus={() => setSearchFocused(true)}
                  placeholder={lang === "tr" ? "Hasta ID ara" : "Search patient ID"}
                />
              </form>
              {view === "dashboard" && searchFocused && patients.length > 0 && (
                <div className="search-suggestions">
                  {patients.slice(0, 6).map((patient) => (
                    <button
                      key={patient.patient_id}
                      type="button"
                      onMouseDown={(event) => event.preventDefault()}
                      onClick={() => {
                        void runWithErrorBoundary(() => openPatient(patient.patient_id));
                      }}
                    >
                      <strong>{patient.patient_id}</strong>
                      <span>{formatDate(patient.last_seen_at, lang)}</span>
                    </button>
                  ))}
                </div>
              )}
            </div>
          )}
          <div className="topbar-actions">
            <button type="button" className="language-toggle" onClick={() => setLang(lang === "tr" ? "en" : "tr")}>TR/EN</button>
            <span className="topbar-divider" aria-hidden="true" />
            <span className="topbar-email">{userEmail}</span>
            <button type="button" className="topbar-icon-button" aria-label={role === "doctor" ? t.doctor : t.adminRole}>
              <UserCircleIcon />
            </button>
            <button type="button" className="topbar-icon-button" onClick={logout} aria-label={lang === "tr" ? "Çıkış yap" : "Logout"}>
              <LogoutIcon />
            </button>
          </div>
        </header>

        {error && <div className="alert">{error}</div>}
        {loading && <div className="info">{t.loading}...</div>}

        {view === "dashboard" && (
          <Dashboard
            t={t}
            lang={lang}
            patients={patients}
            patientOffset={patientOffset}
            patientTotal={patientTotal}
            pageSize={PATIENT_PAGE_SIZE}
            history={history}
            onOpenPatient={(patientId) => {
              void runWithErrorBoundary(() => openPatient(patientId));
            }}
            onPreviousPage={previousPatientPage}
            onNextPage={nextPatientPage}
          />
        )}
        {view === "patient" && (
          <PatientDetail
            t={t}
            lang={lang}
            summary={summary}
            clinicalSummary={clinicalSummary}
            prediction={prediction}
            timeline={timeline}
            history={history}
            onRunPrediction={runPrediction}
            onAdd={() => setModalOpen(true)}
            onRecompute={recomputeFeatures}
          />
        )}
        {view === "admin" && role === "admin" && (
          <AdminDashboard t={t} users={users} audits={audits} modelInfo={modelInfo} thresholds={thresholds} />
        )}
      </main>

      {modalOpen && <EventModal t={t} lang={lang} onClose={() => setModalOpen(false)} onSave={addEvent} />}
    </div>
  );
}

function Dashboard({
  t,
  lang,
  patients,
  patientOffset,
  patientTotal,
  pageSize,
  history,
  onOpenPatient,
  onPreviousPage,
  onNextPage,
}: {
  t: Translations;
  lang: Lang;
  patients: PatientSearchItem[];
  patientOffset: number;
  patientTotal: number;
  pageSize: number;
  history: PredictionHistoryItem[];
  onOpenPatient: (patientId: string) => void;
  onPreviousPage: () => void;
  onNextPage: () => void;
}) {
  const highRiskRows = history.filter((item) => item.risk_band === "high").slice(0, 3);
  const pageStart = patientTotal === 0 ? 0 : patientOffset + 1;
  const pageEnd = Math.min(patientOffset + patients.length, patientTotal);
  const riskTargets: Record<string, string> = {
    I10: lang === "tr" ? "Hipertansiyon" : "Hypertension",
    D50: lang === "tr" ? "Demir eksikliği anemisi" : "Iron deficiency anemia",
    E03: lang === "tr" ? "Hipotiroidi" : "Hypothyroidism",
  };

  return (
    <section className="screen-stack dashboard-screen">
      <div className="dashboard-heading">
        <div>
          <h1>{lang === "tr" ? "Genel Bakış Panosu" : "Overview Dashboard"}</h1>
          <p>{lang === "tr" ? "Güncel hasta metrikleri ve risk analizleri." : "Current patient metrics and risk analyses."}</p>
        </div>
      </div>

      <div className="metric-grid dashboard-metrics">
        <Metric label={lang === "tr" ? "Toplam Hasta" : "Total Patients"} value={formatCount(patientTotal, lang)} icon={<UsersIcon />} />
        <Metric label={lang === "tr" ? "Son Tahminler" : "Recent Predictions"} value={String(history.length)} icon={<TrendIcon />} tag={lang === "tr" ? "Bugün" : "Today"} />
      </div>

      <div className="dashboard-grid">
        <section className="patient-list-card">
          <div className="patient-list-head">
            <h2>{lang === "tr" ? "Hasta Listesi" : "Patient List"}</h2>
          </div>

          <div className="patient-table">
            <div className="patient-table-row patient-table-header">
              <span>{lang === "tr" ? "Hasta ID" : "Patient ID"}</span>
              <span>{lang === "tr" ? "Son Ziyaret" : "Last Visit"}</span>
              <span>{lang === "tr" ? "Durum" : "Status"}</span>
              <span>{lang === "tr" ? "Aksiyon" : "Action"}</span>
            </div>
            {patients.length === 0 ? (
              <p className="empty">{t.emptyPatients}</p>
            ) : (
              patients.map((item) => (
                <div className="patient-table-row" key={item.patient_id}>
                  <strong>{item.patient_id}</strong>
                  <span>{formatDate(item.last_seen_at, lang)}</span>
                  <span><span className="status-pill">{item.is_stale ? t.manualData : t.active}</span></span>
                  <span>
                    <button type="button" className="review-button" onClick={() => onOpenPatient(item.patient_id)}>
                      {lang === "tr" ? "İncele" : "Review"}
                      <ChevronRightIcon />
                    </button>
                  </span>
                </div>
              ))
            )}
          </div>

          <div className="pagination-row dashboard-pagination">
            <span>{formatCount(pageStart, lang)}-{formatCount(pageEnd, lang)} / {formatCount(patientTotal, lang)}</span>
            <div className="row">
              <button className="secondary pagination-button" onClick={onPreviousPage} disabled={patientOffset === 0}>
                {lang === "tr" ? "Önceki" : "Previous"}
              </button>
              <button className="secondary pagination-button" onClick={onNextPage} disabled={patientOffset + pageSize >= patientTotal}>
                {lang === "tr" ? "Sonraki" : "Next"}
              </button>
            </div>
          </div>
        </section>

        <aside className="priority-panel">
          <div className="priority-title">
            <WarningIcon />
            <h2>{lang === "tr" ? "Öncelikli İnceleme" : "Priority Review"}</h2>
          </div>
          {highRiskRows.length === 0 ? (
            <p className="empty priority-empty">{t.emptyHistory}</p>
          ) : (
            highRiskRows.map((row) => (
              <button className="priority-card" key={row.id} onClick={() => onOpenPatient(row.patient_id)}>
                <span className="priority-card-head">
                  <strong>{row.patient_id}</strong>
                  <span>{lang === "tr" ? "Yüksek Risk" : "High Risk"}</span>
                </span>
                <small>{lang === "tr" ? "En Yüksek Risk Hedefi:" : "Highest Risk Target:"}</small>
                <em>{riskTargets[row.label] ?? row.label}</em>
              </button>
            ))
          )}
        </aside>
      </div>
    </section>
  );
}

function DashboardLegacy({
  t,
  lang,
  patients,
  patientStats,
  patientOffset,
  patientTotal,
  pageSize,
  history,
  onOpenPatient,
  onPreviousPage,
  onNextPage,
}: {
  t: Translations;
  lang: Lang;
  patients: PatientSearchItem[];
  patientStats: PatientStats | null;
  patientOffset: number;
  patientTotal: number;
  pageSize: number;
  history: PredictionHistoryItem[];
  onOpenPatient: (patientId: string) => void;
  onPreviousPage: () => void;
  onNextPage: () => void;
}) {
  const highRiskRows = history.filter((item) => item.risk_band === "high").slice(0, 5);
  const pageStart = patientTotal === 0 ? 0 : patientOffset + 1;
  const pageEnd = Math.min(patientOffset + patients.length, patientTotal);
  return (
    <section className="screen-stack">
      <div className="hero-card">
        <div>
          <span className="eyebrow">{t.subtitle}</span>
          <h1>{t.dashboard}</h1>
          <p>{t.recentPatients} ve {t.highQueue.toLocaleLowerCase(lang === "tr" ? "tr-TR" : "en-US")} tek ekranda.</p>
        </div>
        <div className="hero-pulse" aria-hidden="true" />
      </div>
      <div className="metric-grid">
        <Metric label={lang === "tr" ? "Toplam hasta" : "Total patients"} value={formatCount(patientTotal, lang)} helper={t.anonymousRecord} />
        <Metric label={lang === "tr" ? "Listelenen hasta" : "Listed patients"} value={formatCount(patients.length, lang)} helper={t.recentPatients} />
        <Metric label={lang === "tr" ? "Ham klinik veri" : "Raw clinical data"} value={patientStats ? formatCount(patientStats.with_imported_events, lang) : "—"} helper={t.clinicalData} />
        <Metric label={t.history} value={String(history.length)} helper={t.updated} />
      </div>
      <div className="content-grid">
        <Panel title={t.recentPatients}>
          {patients.length === 0 ? (
            <p className="empty">{t.emptyPatients}</p>
          ) : (
            <Table
              rows={patients.map((item) => [
                item.patient_id,
                item.is_stale ? t.manualData : t.active,
                formatDate(item.last_seen_at, lang),
              ])}
              actionLabel={lang === "tr" ? "İncele" : "Review"}
              onAction={(index) => onOpenPatient(patients[index].patient_id)}
            />
          )}
          <div className="pagination-row">
            <span>
              {formatCount(pageStart, lang)}-{formatCount(pageEnd, lang)} / {formatCount(patientTotal, lang)}
            </span>
            <div className="row">
              <button className="secondary" onClick={onPreviousPage} disabled={patientOffset === 0}>
                {lang === "tr" ? "Önceki" : "Previous"}
              </button>
              <button className="secondary" onClick={onNextPage} disabled={patientOffset + pageSize >= patientTotal}>
                {lang === "tr" ? "Sonraki" : "Next"}
              </button>
            </div>
          </div>
        </Panel>
        <Panel title={t.highQueue}>
          {highRiskRows.length === 0 ? (
            <p className="empty">{t.emptyHistory}</p>
          ) : (
            highRiskRows.map((row) => (
              <button className="queue-item" key={row.id} onClick={() => onOpenPatient(row.patient_id)}>
                <strong>{row.patient_id}</strong>
                <span>{row.label} · {riskPercent(row.calibrated_risk)}</span>
              </button>
            ))
          )}
        </Panel>
      </div>
    </section>
  );
}

function PatientDetail({
  t,
  lang,
  summary,
  clinicalSummary,
  prediction,
  timeline,
  history,
  onRunPrediction,
  onAdd,
  onRecompute,
}: {
  t: Translations;
  lang: Lang;
  summary: PatientSummary | null;
  clinicalSummary: ClinicalSummaryResponse | null;
  prediction: PredictionRunResponse | null;
  timeline: EventOut[];
  history: PredictionHistoryItem[];
  onRunPrediction: () => void;
  onAdd: () => void;
  onRecompute: () => void;
}) {
  const [assistantQuestion, setAssistantQuestion] = useState("");
  const [assistantMessages, setAssistantMessages] = useState<AssistantMessage[]>([]);
  const [assistantLoading, setAssistantLoading] = useState(false);
  const [assistantError, setAssistantError] = useState<string | null>(null);
  const patientId = summary?.patient_id;

  useEffect(() => {
    setAssistantQuestion("");
    setAssistantMessages([]);
    setAssistantError(null);
  }, [patientId]);

  async function askAssistant(message: string, task?: AssistantTask) {
    if (!summary || !message.trim()) return;
    setAssistantLoading(true);
    setAssistantError(null);
    const doctorMessage = message.trim();
    setAssistantMessages((items) => [...items, { role: "doctor" as const, content: doctorMessage }].slice(-8));
    try {
      const response = await apiFetch<AssistantChatResponse>(`/patients/${summary.patient_id}/assistant/chat`, {
        method: "POST",
        body: JSON.stringify({ message: doctorMessage, language: lang, task }),
      });
      setAssistantMessages((items) => [
        ...items,
        {
          role: "assistant" as const,
          content: response.answer,
          blocked: response.blocked,
          sources: response.sources,
        },
      ].slice(-8));
      setAssistantQuestion("");
    } catch (caught) {
      if (caught instanceof ApiError) {
        setAssistantError(caught.message);
      } else {
        setAssistantError(lang === "tr" ? "Klinik asistan yanıtı alınamadı." : "Clinical assistant could not respond.");
      }
    } finally {
      setAssistantLoading(false);
    }
  }

  if (!summary) {
    return <p className="empty">{t.emptyPatients}</p>;
  }

  const anchorTime = clinicalSummary?.anchor_time ?? summary.selected_t0;
  const risks = prediction?.risks ?? latestRisksFromHistory(history, lang);
  const diagnosisItems = clinicalSummary?.diagnosis_summary ?? [];
  const labItems = clinicalSummary?.lab_summary ?? [];
  const medicationItems = clinicalSummary?.medication_summary ?? [];
  const attentionItems = clinicalSummary?.attention_items ?? [];

  return (
    <section className="patient-detail-screen">
      <div className="patient-detail-head">
        <div>
          <h1>{summary.patient_id}</h1>
          <p>
            <UserCircleIcon />
            {t.anonymousRecord}
            <span aria-hidden="true">•</span>
            <RefreshIcon />
            {t.recentVisit}: {formatDate(anchorTime, lang)}
          </p>
        </div>
        <div className="patient-detail-actions">
          <button className="secondary detail-action-muted" onClick={onRecompute}>
            <RefreshIcon />
            {t.recompute}
          </button>
          <button className="primary detail-action-primary" onClick={onRunPrediction}>
            <RefreshIcon />
            {t.run}
          </button>
          <button className="primary detail-action-primary" onClick={onAdd}>
            <PlusIcon />
            {t.addEvent}
          </button>
        </div>
      </div>

      {summary.is_stale && <div className="alert">{t.stale}</div>}

      <div className="detail-stat-grid">
        <DetailStatCard icon={<CalendarIcon />} tone="blue" label={t.age} value={summary.age_years ? String(summary.age_years) : t.notAvailable} />
        <DetailStatCard icon={<BloodIcon />} tone="red" label={t.bloodType} value={summary.blood_type || t.notAvailable} />
        <DetailStatCard icon={<RefreshIcon />} tone="primary" label={t.recentVisit} value={formatDate(anchorTime, lang, { dateOnly: true })} />
        <DetailStatCard icon={<ShieldIcon />} tone="slate" label={lang === "tr" ? "Veri Durumu" : "Data Status"} value={summary.is_stale ? (lang === "tr" ? "Güncelleme Gerekli" : "Update Needed") : (lang === "tr" ? "Güncel" : "Current")} />
      </div>

      <SectionTitle icon={<ClipboardIcon />} title={t.currentClinicalSummary} />
      <div className="clinical-modern-grid">
        <DiagnosisOverviewCard items={diagnosisItems} lang={lang} />
        <LabOverviewCard items={labItems} lang={lang} t={t} />
        <MedicationOverviewCard items={medicationItems} lang={lang} t={t} />
        <AttentionOverviewCard items={attentionItems} lang={lang} t={t} />
      </div>

      <ClinicalAssistantPanel
        lang={lang}
        question={assistantQuestion}
        messages={assistantMessages}
        loading={assistantLoading}
        error={assistantError}
        onQuestionChange={setAssistantQuestion}
        onAsk={(message) => void askAssistant(message)}
        onQuickAsk={(message, task) => void askAssistant(message, task)}
      />

      <SectionTitle icon={<TrendIcon />} title={t.calibrated} />
      {risks.length > 0 ? (
        <div className="risk-modern-grid">
          {risks.map((risk) => <RiskOverviewCard key={risk.label} risk={risk} lang={lang} t={t} />)}
        </div>
      ) : (
        <div className="info">{t.emptyPrediction}</div>
      )}

      <div className="detail-bottom-grid">
        <TimelinePanel events={timeline} lang={lang} t={t} />
        <PredictionHistoryPanel history={history} lang={lang} t={t} />
      </div>
    </section>
  );
}

function PatientDetailLegacy({
  t,
  lang,
  summary,
  clinicalSummary,
  prediction,
  history,
  onRunPrediction,
  onAdd,
  onRecompute,
}: {
  t: Translations;
  lang: Lang;
  summary: PatientSummary | null;
  clinicalSummary: ClinicalSummaryResponse | null;
  prediction: PredictionRunResponse | null;
  history: PredictionHistoryItem[];
  onRunPrediction: () => void;
  onAdd: () => void;
  onRecompute: () => void;
}) {
  if (!summary) {
    return <p className="empty">{t.emptyPatients}</p>;
  }

  return (
    <section className="screen-stack">
      <div className="patient-hero">
        <div>
          <span className="eyebrow">{t.selected}</span>
          <h1>{summary.patient_id}</h1>
          <p>{t.anonymousRecord} · {t.updated}: {formatDate(summary.last_seen_at, lang)}</p>
        </div>
        <div className="row">
          <button className="secondary" onClick={onRecompute}>{t.recompute}</button>
          <button className="primary" onClick={onRunPrediction}>{t.run}</button>
          <button className="ghost" onClick={onAdd}>{t.addEvent}</button>
        </div>
      </div>
      {summary.is_stale && <div className="alert">{t.stale}</div>}
      <div className="profile-grid">
        <ProfileCard label={t.age} value={summary.age_years ? String(summary.age_years) : t.notAvailable} helper={t.patientOverview} />
        <ProfileCard label={t.bloodType} value={summary.blood_type || t.notAvailable} helper={t.patientOverview} />
        <ProfileCard label={t.recentVisit} value={formatDate(clinicalSummary?.anchor_time ?? summary.selected_t0, lang)} helper={t.patientOverview} />
      </div>
      <ClinicalSummaryPanel t={t} lang={lang} clinicalSummary={clinicalSummary} />
      <div className="section-heading">
        <div>
          <span className="eyebrow">{t.riskAssessment}</span>
          <h2>{t.calibrated}</h2>
        </div>
        <p>{t.bandInfo}</p>
      </div>
      {prediction ? (
        <div className="risk-grid">
          {prediction.risks.map((risk) => (
            <article className="risk-card" key={risk.label}>
              <div className="risk-head">
                <div>
                  <h2>{risk.label}</h2>
                  <p>{risk.description}</p>
                </div>
                <span className={`badge ${risk.risk_band}`}>{t[risk.risk_band]}</span>
              </div>
              <strong className="risk-value">{riskPercent(risk.calibrated_risk)}</strong>
              <p>{t.calibrated} · {t.relativeBand}: {t[risk.risk_band]}</p>
              <h3>{t.topFeatures}</h3>
              <ul>
                {risk.top_features.map((feature) => (
                  <li key={feature.feature}>
                    <span>{humanizeFeatureName(feature.feature, lang)}: {formatFeatureValue(feature.feature, feature.value, lang, t)}</span>
                    <small className={`signal-direction ${feature.direction}`}>{signalDirectionText(feature.direction, t)}</small>
                  </li>
                ))}
              </ul>
            </article>
          ))}
        </div>
      ) : (
        <div className="info">{t.emptyPrediction}</div>
      )}
      <div className="content-grid single">
        <Panel title={t.history}>
          {history.length === 0 ? (
            <p className="empty">{t.emptyHistory}</p>
          ) : (
            <Table
              rows={history.map((item) => [
                formatDate(item.created_at, lang),
                item.label,
                riskPercent(item.calibrated_risk),
                t[item.risk_band],
                item.model_version,
              ])}
            />
          )}
        </Panel>
      </div>
    </section>
  );
}

function ClinicalAssistantPanel({
  lang,
  question,
  messages,
  loading,
  error,
  onQuestionChange,
  onAsk,
  onQuickAsk,
}: {
  lang: Lang;
  question: string;
  messages: AssistantMessage[];
  loading: boolean;
  error: string | null;
  onQuestionChange: (value: string) => void;
  onAsk: (message: string) => void;
  onQuickAsk: (message: string, task: AssistantTask) => void;
}) {
  const quickActions: { label: string; message: string; task: AssistantTask }[] = lang === "tr"
    ? [
        { label: "Hastayı özetle", message: "Bu hastanın klinik durumunu doktor için kısa ve madde madde özetle.", task: "patient_summary" },
        { label: "Riskleri açıkla", message: "Bu hastanın 365 günlük risk skorlarını klinik sinyallerle açıkla.", task: "risk_explanation" },
        { label: "Eksik veri", message: "Bu hastada klinik karar için eksik görünen veri var mı?", task: "missing_data" },
        { label: "Doktor notu", message: "Bu hasta için tanı koymadan kısa doktor notu taslağı oluştur.", task: "doctor_note" },
      ]
    : [
        { label: "Summarize", message: "Summarize this patient's clinical status for a doctor in short bullets.", task: "patient_summary" },
        { label: "Explain risks", message: "Explain this patient's 365-day risk scores using clinical signals.", task: "risk_explanation" },
        { label: "Missing data", message: "Is there missing data that matters for clinical review?", task: "missing_data" },
        { label: "Doctor note", message: "Draft a short doctor note without making a diagnosis.", task: "doctor_note" },
      ];

  function submit(event: FormEvent) {
    event.preventDefault();
    onAsk(question);
  }

  return (
    <article className="assistant-panel">
      <div className="assistant-head">
        <div>
          <span>{lang === "tr" ? "LLM destekli" : "LLM assisted"}</span>
          <h2>{lang === "tr" ? "Klinik Asistan" : "Clinical Assistant"}</h2>
        </div>
        <em>{lang === "tr" ? "Seçili hasta verisiyle sınırlı" : "Limited to selected patient data"}</em>
      </div>
      <div className="assistant-quick-actions">
        {quickActions.map((action) => (
          <button
            key={action.task}
            type="button"
            className="assistant-chip"
            onClick={() => onQuickAsk(action.message, action.task)}
            disabled={loading}
          >
            {action.label}
          </button>
        ))}
      </div>
      <div className="assistant-messages">
        {messages.length === 0 ? (
          <p className="empty">
            {lang === "tr"
              ? "Hastanın özetini, risklerini, laboratuvarını veya reçete geçmişini sorabilirsiniz."
              : "Ask about the patient's summary, risks, labs, or medication history."}
          </p>
        ) : (
          messages.map((message, index) => (
            <div className={`assistant-message ${message.role} ${message.blocked ? "blocked" : ""}`} key={`${message.role}-${index}`}>
              <strong>{message.role === "doctor" ? (lang === "tr" ? "Doktor" : "Doctor") : (lang === "tr" ? "Asistan" : "Assistant")}</strong>
              <p>{message.content}</p>
              {message.sources && message.sources.length > 0 && (
                <small>{lang === "tr" ? "Kaynak" : "Sources"}: {message.sources.join(", ")}</small>
              )}
            </div>
          ))
        )}
      </div>
      {error && <div className="alert">{error}</div>}
      <form className="assistant-form" onSubmit={submit}>
        <input
          value={question}
          onChange={(event) => onQuestionChange(event.target.value)}
          placeholder={lang === "tr" ? "Örn. Bu hastada D50 riskini artıran sinyaller neler?" : "Example: What signals increase D50 risk for this patient?"}
          maxLength={1000}
        />
        <button className="primary" type="submit" disabled={loading || !question.trim()}>
          {loading ? (lang === "tr" ? "Yanıtlanıyor..." : "Answering...") : (lang === "tr" ? "Sor" : "Ask")}
        </button>
      </form>
    </article>
  );
}

function DetailStatCard({ icon, tone, label, value }: { icon: React.ReactNode; tone: string; label: string; value: string }) {
  return (
    <article className="detail-stat-card">
      <div className={`detail-stat-icon ${tone}`}>{icon}</div>
      <div>
        <span>{label}</span>
        <strong>{value}</strong>
      </div>
    </article>
  );
}

function SectionTitle({ icon, title }: { icon: React.ReactNode; title: string }) {
  return (
    <div className="detail-section-title">
      {icon}
      <h2>{title}</h2>
    </div>
  );
}

function DiagnosisOverviewCard({ items, lang }: { items: ClinicalSummaryItem[]; lang: Lang }) {
  const total = clinicalItemByKey(items, "dx_count_all");
  const recent = clinicalItemByKey(items, "dx_count_365d");
  const active = clinicalItemByKey(items, "comorb_active_all") ?? clinicalItemByKey(items, "comorb_active_365d");
  const groups = splitClinicalDetail(active, lang).slice(0, 5);
  return (
    <article className="detail-clinical-card">
      <div className="detail-card-head">
        <h3>{lang === "tr" ? "Tanı Özeti" : "Diagnosis Summary"}</h3>
        <span>{summaryCountText(total, recent, lang)}</span>
      </div>
      <div className="chip-row">
        {groups.length > 0 ? groups.map((group) => <span className="soft-chip" key={group}>{group}</span>) : <span className="soft-chip">{lang === "tr" ? "Tanı grubu yok" : "No diagnosis group"}</span>}
      </div>
    </article>
  );
}

function LabOverviewCard({ items, lang, t }: { items: ClinicalSummaryItem[]; lang: Lang; t: Translations }) {
  const labs = [
    ["HGB", lang === "tr" ? "Hemoglobin" : "Hemoglobin"],
    ["FERRITIN", "Ferritin"],
    ["TSH", "TSH"],
    ["FT4", "FT4"],
  ];
  return (
    <article className="detail-clinical-card">
      <h3>{t.labSummary}</h3>
      <div className="lab-status-list">
        {labs.map(([key, label]) => {
          const item = items.find((candidate) => candidate.key.includes(`lab_${key}`));
          return (
            <div className="lab-status-row" key={key}>
              <span>{label}</span>
              <strong className={`lab-status ${item?.status ?? "info"}`}>{labStatusText(item, lang, t)}</strong>
            </div>
          );
        })}
      </div>
    </article>
  );
}

function MedicationOverviewCard({ items, lang, t }: { items: ClinicalSummaryItem[]; lang: Lang; t: Translations }) {
  const first = items.find((item) => item.value);
  const detail = first ? clinicalItemDetail(first, lang) : null;
  const groupMatch = detail?.match(lang === "tr" ? /Grup: ([^·]+)/ : /Group: ([^·]+)/);
  const group = groupMatch?.[1]?.trim();
  return (
    <article className="detail-clinical-card">
      <h3>{t.medicationSummary}</h3>
      {first ? (
        <>
          <div className="medication-box">
            <strong>{clinicalItemValue(first, lang, t)}</strong>
            {detail && <span>{detail.split("·")[0].trim()}</span>}
          </div>
          <div className="chip-row">
            {group && <span className="blue-chip">{group}</span>}
            <span className="blue-chip">{lang === "tr" ? "Reçete" : "Medication"}</span>
          </div>
        </>
      ) : (
        <p className="empty">{t.noValue}</p>
      )}
    </article>
  );
}

function AttentionOverviewCard({ items, lang, t }: { items: ClinicalSummaryItem[]; lang: Lang; t: Translations }) {
  const warning = items.find((item) => item.status === "warning") ?? items[0];
  const text = warning ? clinicalItemDetail(warning, lang) || clinicalItemLabel(warning, lang) : t.noValue;
  return (
    <article className="detail-clinical-card">
      <div className="attention-title">
        <WarningIcon />
        <h3>{t.attentionSummary}</h3>
      </div>
      <div className={`attention-box ${warning?.status === "warning" ? "warning" : ""}`}>
        <strong>!</strong>
        <span>{text}</span>
      </div>
    </article>
  );
}

function RiskOverviewCard({ risk, lang, t }: { risk: PredictionRisk; lang: Lang; t: Translations }) {
  const topFeature = risk.top_features[0];
  return (
    <article className={`risk-overview-card ${risk.risk_band}`}>
      <div className="risk-overview-head">
        <h3>{risk.label} {riskDescription(risk.label, lang)}</h3>
        <span className={`badge ${risk.risk_band}`}>{t[risk.risk_band]}</span>
      </div>
      <strong>{riskPercent(risk.calibrated_risk)}</strong>
      <span>{lang === "tr" ? "Sinyaller" : "Signals"}</span>
      <div className="risk-signal-line">
        <TrendIcon />
        {topFeature ? humanizeFeatureName(topFeature.feature, lang) : t.noValue}
      </div>
    </article>
  );
}

function TimelinePanel({ events, lang, t }: { events: EventOut[]; lang: Lang; t: Translations }) {
  return (
    <article className="detail-large-card timeline-panel">
      <SectionTitle icon={<RefreshIcon />} title={t.timeline} />
      {events.length === 0 ? (
        <p className="empty">{t.emptyTimeline}</p>
      ) : (
        <div className="timeline-list">
          {events.slice(0, 6).map((event) => (
            <div className="timeline-row" key={event.id}>
              <div className={`timeline-dot ${event.event_type}`}>{timelineIcon(event.event_type)}</div>
              <div>
                <time>{formatDate(event.event_time, lang, { dateOnly: true })}</time>
                <strong>{timelineTitle(event, lang)}</strong>
                <span>{timelineDetail(event, lang)}</span>
              </div>
            </div>
          ))}
        </div>
      )}
    </article>
  );
}

function PredictionHistoryPanel({ history, lang, t }: { history: PredictionHistoryItem[]; lang: Lang; t: Translations }) {
  return (
    <article className="detail-large-card prediction-history-panel">
      <SectionTitle icon={<ChartBarsIcon />} title={t.history} />
      {history.length === 0 ? (
        <div className="history-placeholder">
          <ChartBarsIcon />
          <span>{lang === "tr" ? "Grafik verisi yükleniyor..." : "Chart data loading..."}</span>
        </div>
      ) : (
        <div className="history-list">
          {history.slice(0, 5).map((item) => (
            <div className="history-row" key={item.id}>
              <span>{formatDate(item.created_at, lang, { dateOnly: true })}</span>
              <strong>{item.label}</strong>
              <em>{riskPercent(item.calibrated_risk)} · {t[item.risk_band]}</em>
            </div>
          ))}
        </div>
      )}
    </article>
  );
}

function clinicalItemByKey(items: ClinicalSummaryItem[], key: string) {
  return items.find((item) => item.key === key);
}

function splitClinicalDetail(item: ClinicalSummaryItem | undefined, lang: Lang) {
  const detail = item ? clinicalItemDetail(item, lang) : null;
  if (!detail || detail === "Yok" || detail === "None") return [];
  return detail.split(",").map((part) => part.trim()).filter(Boolean);
}

function summaryCountText(total: ClinicalSummaryItem | undefined, recent: ClinicalSummaryItem | undefined, lang: Lang) {
  const totalValue = total?.value ?? 0;
  const recentValue = recent?.value ?? 0;
  return lang === "tr" ? `${totalValue} Toplam, ${recentValue} Yakın` : `${totalValue} Total, ${recentValue} Recent`;
}

function labStatusText(item: ClinicalSummaryItem | undefined, lang: Lang, t: Translations) {
  if (!item) return t.notAvailable;
  if (item.status === "warning") return lang === "tr" ? "Düşük/Yüksek" : "Abnormal";
  if (item.status === "normal") return lang === "tr" ? "Normal" : "Normal";
  return clinicalItemValue(item, lang, t);
}

function riskDescription(label: string, lang: Lang) {
  const labels: Record<string, { tr: string; en: string }> = {
    I10: { tr: "Hipertansiyon", en: "Hypertension" },
    D50: { tr: "Demir Eksikliği Anemisi", en: "Iron Deficiency Anemia" },
    E03: { tr: "Hipotiroidi", en: "Hypothyroidism" },
  };
  return labels[label]?.[lang] ?? label;
}

function latestRisksFromHistory(history: PredictionHistoryItem[], lang: Lang): PredictionRisk[] {
  const seen = new Set<string>();
  const risks: PredictionRisk[] = [];
  for (const item of history) {
    if (seen.has(item.label)) continue;
    seen.add(item.label);
    risks.push({
      label: item.label,
      description: riskDescription(item.label, lang),
      raw_score: item.raw_score,
      calibrated_risk: item.calibrated_risk,
      risk_band: item.risk_band,
      top_features: item.top_features_json ?? [],
    });
  }
  return risks.sort((first, second) => ["I10", "D50", "E03"].indexOf(first.label) - ["I10", "D50", "E03"].indexOf(second.label));
}

function timelineIcon(eventType: EventType) {
  if (eventType === "LAB") return <FlaskIcon />;
  if (eventType === "RX") return <RxIcon />;
  return <DiagnosisIcon />;
}

function timelineTitle(event: EventOut, lang: Lang) {
  if (event.event_type === "LAB") return lang === "tr" ? "Laboratuvar Sonuçları Alındı" : "Lab Results Received";
  if (event.event_type === "RX") return lang === "tr" ? "Yeni Reçete Yazıldı" : "New Prescription Added";
  return lang === "tr" ? "Tanı Kaydı Eklendi" : "Diagnosis Added";
}

function timelineDetail(event: EventOut, lang: Lang) {
  if (event.event_type === "LAB") {
    const value = event.value_num === null || event.value_num === undefined ? "" : `: ${event.value_num}${event.unit ? ` ${event.unit}` : ""}`;
    return `${event.code}${value}`;
  }
  if (event.event_type === "RX") {
    return event.value_text ? `${event.code} · ${event.value_text}` : event.code;
  }
  return event.value_text ? `${event.code} · ${event.value_text}` : event.code;
}

function ClinicalSummaryPanel({
  t,
  lang,
  clinicalSummary,
}: {
  t: Translations;
  lang: Lang;
  clinicalSummary: ClinicalSummaryResponse | null;
}) {
  if (!clinicalSummary) {
    return <div className="info">{t.loading}...</div>;
  }
  const notice = clinicalSummary.data_quality === "feature_fallback"
    ? t.featureFallbackNotice
    : clinicalSummary.data_quality === "mixed"
      ? t.mixedDataNotice
      : null;
  return (
    <section className="clinical-summary">
      <div className="section-heading">
        <div>
          <span className="eyebrow">{t.patientOverview}</span>
          <h2>{t.currentClinicalSummary}</h2>
        </div>
        <p>{t.recentVisit}: {formatDate(clinicalSummary.anchor_time, lang)} · {t.summaryGenerated}: {formatDate(clinicalSummary.generated_at, lang)}</p>
      </div>
      {notice && <div className="info">{notice}</div>}
      <div className="clinical-grid">
        <ClinicalSummaryCard title={t.diagnosisSummary} items={clinicalSummary.diagnosis_summary} lang={lang} t={t} />
        <ClinicalSummaryCard title={t.labSummary} items={clinicalSummary.lab_summary} lang={lang} t={t} />
        <ClinicalSummaryCard title={t.medicationSummary} items={clinicalSummary.medication_summary} lang={lang} t={t} />
        <ClinicalSummaryCard title={t.attentionSummary} items={clinicalSummary.attention_items} lang={lang} t={t} />
      </div>
    </section>
  );
}

function ClinicalSummaryCard({
  title,
  items,
  lang,
  t,
}: {
  title: string;
  items: ClinicalSummaryItem[];
  lang: Lang;
  t: Translations;
}) {
  return (
    <article className="clinical-card">
      <h3>{title}</h3>
      <div className="clinical-items">
        {items.map((item) => (
          <div className={`clinical-item ${item.status}`} key={item.key}>
            <span>{clinicalItemLabel(item, lang)}</span>
            <strong>{clinicalItemValue(item, lang, t)}</strong>
            {clinicalItemDetail(item, lang) && clinicalItemValue(item, lang, t) !== clinicalItemDetail(item, lang) && <small>{clinicalItemDetail(item, lang)}</small>}
          </div>
        ))}
      </div>
    </article>
  );
}

function clinicalItemLabel(item: ClinicalSummaryItem, lang: Lang) {
  return lang === "tr" ? item.label_tr : item.label_en;
}

function clinicalItemDetail(item: ClinicalSummaryItem, lang: Lang) {
  return lang === "tr" ? item.detail_tr : item.detail_en;
}

function clinicalItemValue(item: ClinicalSummaryItem, lang: Lang, t: Translations) {
  if (item.value === null || item.value === undefined || item.value === "") {
    return clinicalItemDetail(item, lang) || t.noValue;
  }
  if (typeof item.value === "boolean") {
    return item.value ? t.yes : t.no;
  }
  if (typeof item.value === "number") {
    return `${item.value.toLocaleString(lang === "tr" ? "tr-TR" : "en-US")}${item.unit ? ` ${item.unit}` : ""}`;
  }
  return `${item.value}${item.unit ? ` ${item.unit}` : ""}`;
}

function AdminDashboard({
  t,
  users,
  audits,
  modelInfo,
  thresholds,
}: {
  t: Translations;
  users: UserOut[];
  audits: AuditLogOut[];
  modelInfo: Record<string, unknown> | null;
  thresholds: Record<string, Record<string, number>>;
}) {
  const thresholdRows = Object.entries(thresholds).map(([label, values]) => [
    label,
    `medium >= ${riskPercent(values.medium_min_inclusive ?? 0)}`,
    `high >= ${riskPercent(values.high_min_inclusive ?? 0)}`,
  ]);

  return (
    <section>
      <div className="page-title">
        <div>
          <span>doctor/admin</span>
          <h1>{t.admin}</h1>
        </div>
      </div>
      <div className="content-grid wide">
        <Panel title={t.users}>
          <Table rows={users.map((user) => [user.email, user.role, user.is_active ? t.active : t.inactive])} />
        </Panel>
        <Panel title={t.model}>
          <Table rows={[[t.modelVersion, String(modelInfo?.active_model ?? "-")], [t.riskAssessment, t.active]]} />
        </Panel>
        <Panel title={t.thresholds}>
          <Table rows={thresholdRows} />
        </Panel>
        <Panel title={t.audit}>
          <Table rows={audits.map((audit) => [audit.action, audit.patient_id ?? "-", audit.entity_type, audit.created_at])} />
        </Panel>
      </div>
    </section>
  );
}

function EventModal({
  t,
  lang,
  onClose,
  onSave,
}: {
  t: Translations;
  lang: Lang;
  onClose: () => void;
  onSave: (payload: {
    event_time: string;
    event_type: EventType;
    code: string;
    value_num: number | null;
    value_text: string | null;
    unit: string | null;
  }) => void;
}) {
  const [eventType, setEventType] = useState<EventType>("DX");
  const [eventTime, setEventTime] = useState(new Date().toISOString().slice(0, 16));
  const [code, setCode] = useState(diagnosisOptions[0].code);
  const [value, setValue] = useState("");
  const [unit, setUnit] = useState(labOptions[0].units?.[0] ?? "");
  const [note, setNote] = useState("");
  const options = eventType === "DX" ? diagnosisOptions : eventType === "LAB" ? labOptions : medicationOptions;
  const selectedOption = options.find((option) => option.code === code) ?? options[0];

  function changeEventType(nextType: EventType) {
    const nextOptions = nextType === "DX" ? diagnosisOptions : nextType === "LAB" ? labOptions : medicationOptions;
    setEventType(nextType);
    setCode(nextOptions[0].code);
    setValue("");
    setUnit(nextOptions[0].units?.[0] ?? "");
    setNote("");
  }

  function changeCode(nextCode: string) {
    const nextOption = options.find((option) => option.code === nextCode);
    setCode(nextCode);
    setUnit(nextOption?.units?.[0] ?? "");
  }

  function submit(event: FormEvent) {
    event.preventDefault();
    onSave({
      event_time: new Date(eventTime).toISOString(),
      event_type: eventType,
      code,
      value_num: eventType === "LAB" && value ? Number(value) : null,
      value_text: note || selectedOption?.[lang] || null,
      unit: eventType === "LAB" ? unit || null : null,
    });
  }

  return (
    <div className="modal-backdrop">
      <form className="modal" onSubmit={submit}>
        <h2>{t.addEvent}</h2>
        <label>
          {lang === "tr" ? "Kayıt türü" : "Record type"}
          <select value={eventType} onChange={(event) => changeEventType(event.target.value as EventType)}>
            <option value="DX">{t.dx}</option>
            <option value="LAB">{t.lab}</option>
            <option value="RX">{t.rx}</option>
          </select>
        </label>
        <label>
          {lang === "tr" ? "Tarih" : "Date"}
          <input type="datetime-local" value={eventTime} onChange={(event) => setEventTime(event.target.value)} />
        </label>
        <label>
          {eventType === "DX" ? t.dx : eventType === "LAB" ? t.lab : t.rx}
          <select value={code} onChange={(event) => changeCode(event.target.value)} required>
            {options.map((option) => (
              <option key={option.code} value={option.code}>{option[lang]}</option>
            ))}
          </select>
        </label>
        {eventType === "LAB" && (
          <>
            <label>
              {t.value}
              <input placeholder={t.value} type="number" step="any" value={value} onChange={(event) => setValue(event.target.value)} required />
            </label>
            <label>
              {t.unit}
              <select value={unit} onChange={(event) => setUnit(event.target.value)}>
                {(selectedOption.units ?? []).map((unitOption) => (
                  <option key={unitOption} value={unitOption}>{unitOption}</option>
                ))}
              </select>
            </label>
          </>
        )}
        <label>
          {t.note}
          <input placeholder={t.note} value={note} onChange={(event) => setNote(event.target.value)} />
        </label>
        <div className="row end">
          <button type="button" className="ghost" onClick={onClose}>{t.cancel}</button>
          <button className="primary" type="submit">{t.save}</button>
        </div>
      </form>
    </div>
  );
}

function Metric({
  label,
  value,
  helper,
  icon,
  tag,
  accent = false,
}: {
  label: string;
  value: string;
  helper?: string;
  icon?: React.ReactNode;
  tag?: string;
  accent?: boolean;
}) {
  return (
    <article className={`metric ${accent ? "accent" : ""}`}>
      <div>
        <span>{label}</span>
        <strong>{value}</strong>
        {helper && <small>{helper}</small>}
      </div>
      {icon && !tag && <div className="metric-icon">{icon}</div>}
      {tag && <em className="metric-tag">{icon}{tag}</em>}
    </article>
  );
}

function ProfileCard({ label, value, helper }: { label: string; value: string; helper: string }) {
  return (
    <article className="profile-card">
      <span>{label}</span>
      <strong>{value}</strong>
      <small>{helper}</small>
    </article>
  );
}

function Panel({ title, children }: { title: string; children: React.ReactNode }) {
  return <section className="panel"><h2>{title}</h2>{children}</section>;
}

function Table({
  rows,
  actionLabel,
  onAction,
}: {
  rows: string[][];
  actionLabel?: string;
  onAction?: (index: number) => void;
}) {
  return (
    <div className="table-wrap">
      <table>
        <tbody>
          {rows.map((row, rowIndex) => (
            <tr key={`${row.join("-")}-${rowIndex}`}>
              {row.map((cell, cellIndex) => <td key={`${cell}-${cellIndex}`}>{cell}</td>)}
              {onAction && <td><button className="text" onClick={() => onAction(rowIndex)}>{actionLabel}</button></td>}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
