create table if not exists users (
  id bigserial primary key,
  email text not null unique,
  password_hash text not null,
  role text not null check (role in ('doctor', 'admin')),
  is_active boolean not null default true,
  created_at timestamptz not null default now()
);

create table if not exists patients (
  patient_id text primary key,
  first_seen_at timestamptz,
  last_seen_at timestamptz,
  age_years smallint check (age_years is null or (age_years >= 0 and age_years <= 130)),
  blood_type text,
  demographics_observed_at timestamptz,
  display_label text
);

create table if not exists visits (
  patient_id text not null references patients(patient_id),
  visit_time timestamptz not null,
  primary key (patient_id, visit_time)
);

create table if not exists events (
  id bigserial primary key,
  patient_id text not null references patients(patient_id),
  event_time timestamptz not null,
  event_type text not null check (event_type in ('DX', 'LAB', 'RX')),
  code text not null,
  value_num double precision,
  value_text text,
  unit text,
  refmin double precision,
  refmax double precision,
  source text not null check (source in ('imported', 'manual')),
  created_at timestamptz not null default now()
);

create index if not exists idx_events_patient_time on events(patient_id, event_time desc);
create index if not exists idx_events_type_code on events(event_type, code);

create table if not exists patient_features (
  patient_id text not null references patients(patient_id),
  t0 timestamptz not null,
  features_json jsonb not null,
  feature_version text not null,
  is_stale boolean not null default false,
  updated_at timestamptz not null default now(),
  primary key (patient_id, t0)
);

create table if not exists predictions (
  id bigserial primary key,
  patient_id text not null references patients(patient_id),
  t0 timestamptz not null,
  label text not null check (label in ('I10', 'D50', 'E03')),
  raw_score double precision not null,
  calibrated_risk double precision not null,
  risk_band text not null check (risk_band in ('low', 'medium', 'high')),
  model_version text not null,
  top_features_json jsonb not null,
  created_by bigint references users(id),
  created_at timestamptz not null default now()
);

create index if not exists idx_predictions_patient_created on predictions(patient_id, created_at desc);

create table if not exists model_versions (
  model_version text primary key,
  artifact_path text not null,
  metrics_json jsonb not null,
  is_active boolean not null default false,
  created_at timestamptz not null default now()
);

create table if not exists audit_logs (
  id bigserial primary key,
  actor_user_id bigint references users(id),
  action text not null,
  patient_id text references patients(patient_id),
  entity_type text not null,
  entity_id text,
  before_json jsonb,
  after_json jsonb,
  created_at timestamptz not null default now()
);

create index if not exists idx_audit_patient_created on audit_logs(patient_id, created_at desc);
create index if not exists idx_audit_actor_created on audit_logs(actor_user_id, created_at desc);
