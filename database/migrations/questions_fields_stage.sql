-- New question fields. Run in the Supabase SQL editor, before the papers SQL.
BEGIN;
ALTER TABLE questions_question ADD COLUMN IF NOT EXISTS keep_option_order boolean NOT NULL DEFAULT false;
COMMIT;
