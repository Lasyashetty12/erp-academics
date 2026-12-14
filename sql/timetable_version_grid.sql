-- Adds the saved generator grid to timetable versions.
-- Run once in the Supabase SQL editor. Hand-written on purpose: do not run manage.py migrate on this database.

ALTER TABLE timetable_timetableversion
  ADD COLUMN IF NOT EXISTS grid jsonb NOT NULL DEFAULT '{}'::jsonb;

-- Keep Django's migration history in step, as the earlier scripts did.
SELECT setval(pg_get_serial_sequence('django_migrations', 'id'),
              COALESCE((SELECT MAX(id) FROM django_migrations), 1));

INSERT INTO django_migrations (app, name, applied)
SELECT 'timetable', '0004_timetable_version_grid', now()
WHERE NOT EXISTS (
  SELECT 1 FROM django_migrations WHERE app = 'timetable' AND name = '0004_timetable_version_grid'
);
