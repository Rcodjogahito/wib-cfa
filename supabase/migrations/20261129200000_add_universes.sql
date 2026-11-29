-- WIB CFA - Universes (session 69, phase 1)
-- Adds a "universe" dimension so that "classic" (curriculum 2025-2026, archive)
-- and "2027" (curriculum 2027) live side by side in the same database.
-- Purely additive and backward compatible: every existing row gets 'classic',
-- and the previous application code keeps working unchanged.

ALTER TABLE questions     ADD COLUMN IF NOT EXISTS universe TEXT NOT NULL DEFAULT 'classic';
ALTER TABLE flashcards    ADD COLUMN IF NOT EXISTS universe TEXT NOT NULL DEFAULT 'classic';
ALTER TABLE user_attempts ADD COLUMN IF NOT EXISTS universe TEXT NOT NULL DEFAULT 'classic';
ALTER TABLE user_sessions ADD COLUMN IF NOT EXISTS universe TEXT NOT NULL DEFAULT 'classic';
ALTER TABLE user_progress ADD COLUMN IF NOT EXISTS universe TEXT NOT NULL DEFAULT 'classic';

ALTER TABLE questions     ADD CONSTRAINT questions_universe_check     CHECK (universe IN ('classic', '2027'));
ALTER TABLE flashcards    ADD CONSTRAINT flashcards_universe_check    CHECK (universe IN ('classic', '2027'));
ALTER TABLE user_attempts ADD CONSTRAINT user_attempts_universe_check CHECK (universe IN ('classic', '2027'));
ALTER TABLE user_sessions ADD CONSTRAINT user_sessions_universe_check CHECK (universe IN ('classic', '2027'));
ALTER TABLE user_progress ADD CONSTRAINT user_progress_universe_check CHECK (universe IN ('classic', '2027'));

-- Progress is tracked per (user, universe, topic): several topic names
-- (Quantitative Methods, Economics, Fixed Income...) exist in both universes.
ALTER TABLE user_progress DROP CONSTRAINT IF EXISTS user_progress_user_id_topic_key;
ALTER TABLE user_progress ADD CONSTRAINT user_progress_user_universe_topic_key UNIQUE (user_id, universe, topic);

CREATE INDEX IF NOT EXISTS idx_questions_universe_topic  ON questions (universe, topic);
CREATE INDEX IF NOT EXISTS idx_flashcards_universe_topic ON flashcards (universe, topic);
CREATE INDEX IF NOT EXISTS idx_attempts_user_universe    ON user_attempts (user_id, universe);
CREATE INDEX IF NOT EXISTS idx_sessions_user_universe    ON user_sessions (user_id, universe, session_type);

-- Per-user, per-universe state: diagnostic result and last time the universe was opened.
-- (The classic diagnostic stays in users.diagnostic_done / diagnostic_score.)
CREATE TABLE IF NOT EXISTS user_universes (
    id               UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id          UUID NOT NULL REFERENCES users(id),
    universe         TEXT NOT NULL CHECK (universe IN ('classic', '2027')),
    diagnostic_done  BOOLEAN NOT NULL DEFAULT FALSE,
    diagnostic_score NUMERIC,
    last_opened_at   TIMESTAMPTZ,
    created_at       TIMESTAMPTZ DEFAULT NOW(),
    UNIQUE (user_id, universe)
);

ALTER TABLE user_universes ENABLE ROW LEVEL SECURITY;
CREATE POLICY user_universes_select ON user_universes FOR SELECT USING (true);
CREATE POLICY user_universes_insert ON user_universes FOR INSERT WITH CHECK (true);
CREATE POLICY user_universes_update ON user_universes FOR UPDATE USING (true);
