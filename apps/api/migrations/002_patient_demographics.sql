alter table patients
  add column if not exists age_years smallint,
  add column if not exists blood_type text,
  add column if not exists demographics_observed_at timestamptz;

do $$
begin
  if not exists (
    select 1
    from pg_constraint
    where conname = 'patients_age_years_valid'
  ) then
    alter table patients
      add constraint patients_age_years_valid
      check (age_years is null or (age_years >= 0 and age_years <= 130));
  end if;
end $$;
