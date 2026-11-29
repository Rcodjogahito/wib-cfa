-- WIB CFA - Traceability of curriculum questions (session 69, phase 2)
-- Additive: new nullable columns, classic rows untouched (all NULL).
--   source_ref   stable reference of the curriculum item, e.g. V01-LM04-PT-001
--   module_no    learning module number within the topic
--   module       "LM4 · The Time Value of Money in Finance"
--   item_type    pre_test | knowledge_check | question_set | self_assessment | case_study | practice
--   source_page  printed page in the 2027 PDF volume
--   meta         JSON: volume, block title, number, LOS of the module, corrections applied

ALTER TABLE questions ADD COLUMN IF NOT EXISTS source_ref  TEXT;
ALTER TABLE questions ADD COLUMN IF NOT EXISTS module_no   INTEGER;
ALTER TABLE questions ADD COLUMN IF NOT EXISTS module      TEXT;
ALTER TABLE questions ADD COLUMN IF NOT EXISTS item_type   TEXT;
ALTER TABLE questions ADD COLUMN IF NOT EXISTS source_page INTEGER;
ALTER TABLE questions ADD COLUMN IF NOT EXISTS meta        JSONB;

CREATE UNIQUE INDEX IF NOT EXISTS uq_questions_source_ref ON questions (source_ref) WHERE source_ref IS NOT NULL;
CREATE INDEX IF NOT EXISTS idx_questions_universe_module ON questions (universe, topic, module_no);
