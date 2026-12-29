-- Old journal entries have no reliable activity number. Let the teacher assign one.
ALTER TABLE lm_note ADD COLUMN position INTEGER CHECK(position>0);
CREATE TRIGGER lm_note_step_insert BEFORE INSERT ON lm_note
WHEN NEW.position IS NOT NULL AND NOT EXISTS (
    SELECT 1 FROM lm_meeting m JOIN lm_step s ON s.revision_id=m.revision_id
    WHERE m.id=NEW.meeting_id AND s.position=NEW.position)
BEGIN
    SELECT RAISE(ABORT,'Unknown meeting activity');
END;
CREATE TRIGGER lm_note_step_update BEFORE UPDATE OF position,meeting_id ON lm_note
WHEN NEW.position IS NOT NULL AND NOT EXISTS (
    SELECT 1 FROM lm_meeting m JOIN lm_step s ON s.revision_id=m.revision_id
    WHERE m.id=NEW.meeting_id AND s.position=NEW.position)
BEGIN
    SELECT RAISE(ABORT,'Unknown meeting activity');
END;

-- Keep each run's printed meeting details separate from a reusable edition.
CREATE TABLE lm_meeting_details (
    meeting_id TEXT PRIMARY KEY NOT NULL REFERENCES lm_meeting,
    minutes INTEGER NOT NULL CHECK(minutes>0),
    location TEXT NOT NULL CHECK(trim(location)<>''),
    zone TEXT NOT NULL
);
CREATE TRIGGER lm_meeting_details_lock BEFORE UPDATE ON lm_meeting_details
WHEN (SELECT state FROM lm_meeting WHERE id=OLD.meeting_id)='closed'
BEGIN
    SELECT RAISE(ABORT,'Meeting is locked');
END;
