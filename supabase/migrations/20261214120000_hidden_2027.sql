-- WIB CFA - Hidden 2027 questions (session 72)
-- Same rule as 'classic_hidden': a 2027 question taken out of the bank
-- (duplicate, defect) gets universe = '2027_hidden'. Row and answer history
-- are kept, no page draws from it, a session already started still restores it.
-- Reversible: set universe back to '2027'. Only the questions table accepts it.

ALTER TABLE questions DROP CONSTRAINT IF EXISTS questions_universe_check;
ALTER TABLE questions ADD CONSTRAINT questions_universe_check
  CHECK (universe IN ('classic', '2027', 'classic_hidden', '2027_hidden'));
