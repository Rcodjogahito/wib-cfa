-- WIB CFA - Phase 4: study notes, formula sheets and module-level flashcards (2027 universe)
-- Purely additive: two nullable columns on flashcards (classic rows keep NULL) and one new table.

ALTER TABLE flashcards ADD COLUMN IF NOT EXISTS lm   INTEGER;
ALTER TABLE flashcards ADD COLUMN IF NOT EXISTS meta JSONB;
CREATE INDEX IF NOT EXISTS idx_flashcards_universe_topic_lm ON flashcards (universe, topic, lm);

-- One row per learning module ('module': title + LOS in meta), per study note ('note': Markdown body)
-- and per formula of the formula sheet ('formula': name in title, formula + where in body/meta).
CREATE TABLE IF NOT EXISTS study_items (
    id         TEXT PRIMARY KEY,
    universe   TEXT NOT NULL CHECK (universe IN ('classic', '2027')),
    topic      TEXT NOT NULL,
    lm         INTEGER NOT NULL,
    kind       TEXT NOT NULL CHECK (kind IN ('module', 'note', 'formula')),
    position   INTEGER NOT NULL DEFAULT 0,
    title      TEXT NOT NULL,
    body_md    TEXT NOT NULL DEFAULT '',
    meta       JSONB,
    updated_at TIMESTAMPTZ DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS idx_study_items_lookup ON study_items (universe, topic, kind, lm, position);

ALTER TABLE study_items ENABLE ROW LEVEL SECURITY;
CREATE POLICY study_items_read ON study_items FOR SELECT USING (true);
