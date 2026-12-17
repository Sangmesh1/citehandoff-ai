PRAGMA foreign_keys = ON;
BEGIN IMMEDIATE;

-- Offering an empty form is independent of the support outcome. Existing
-- suggestions must still replay, and no turn can authorize a lead write.
ALTER TABLE turns RENAME COLUMN proposed_tool TO previous_tool;
ALTER TABLE turns ADD COLUMN proposed_tool TEXT
    CHECK (proposed_tool IS NULL OR proposed_tool = 'prepare_lead');
UPDATE turns SET proposed_tool = previous_tool WHERE previous_tool IS NOT NULL;
ALTER TABLE turns DROP COLUMN previous_tool;

PRAGMA user_version = 6;
COMMIT;
