create unique index if not exists idx_events_imported_dedupe
on events (
  patient_id,
  event_time,
  event_type,
  code,
  coalesce(value_num, '-Infinity'::double precision),
  coalesce(value_text, ''),
  coalesce(unit, ''),
  coalesce(refmin, '-Infinity'::double precision),
  coalesce(refmax, '-Infinity'::double precision)
)
where source = 'imported';
