-- WIB CFA - Hidden classic questions (session 71)
-- Defective classic questions that cannot be corrected from their source are
-- moved out of the classic bank by setting universe = 'classic_hidden'.
-- Rows are kept (answer history keeps its question_id); no page draws from
-- 'classic_hidden'. Reversible: set universe back to 'classic'.
-- Only the questions table accepts the new value.

ALTER TABLE questions DROP CONSTRAINT IF EXISTS questions_universe_check;
ALTER TABLE questions ADD CONSTRAINT questions_universe_check
  CHECK (universe IN ('classic', '2027', 'classic_hidden'));
