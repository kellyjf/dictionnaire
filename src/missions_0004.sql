CREATE TABLE lm_course (
    id TEXT PRIMARY KEY NOT NULL, title TEXT NOT NULL, zone TEXT NOT NULL
);
CREATE TABLE lm_lesson (
    id TEXT PRIMARY KEY NOT NULL, theme_id TEXT NOT NULL REFERENCES lm_resource,
    title TEXT NOT NULL, minutes INTEGER NOT NULL CHECK(minutes>0)
);
CREATE TABLE lm_plan (
    course_id TEXT NOT NULL REFERENCES lm_course, position INTEGER NOT NULL CHECK(position>0),
    lesson_id TEXT NOT NULL REFERENCES lm_lesson, PRIMARY KEY(course_id,position)
);
CREATE TABLE lm_revision (
    id TEXT PRIMARY KEY NOT NULL, lesson_id TEXT NOT NULL REFERENCES lm_lesson,
    number INTEGER NOT NULL CHECK(number>0), status TEXT NOT NULL CHECK(status IN ('draft','published')),
    version INTEGER NOT NULL CHECK(version>=0), digest TEXT, packet_json TEXT,
    UNIQUE(lesson_id,number),
    CHECK(status='draft' OR (digest IS NOT NULL AND packet_json IS NOT NULL))
);
CREATE UNIQUE INDEX lm_one_draft ON lm_revision(lesson_id) WHERE status='draft';
CREATE TABLE lm_step (
    revision_id TEXT NOT NULL REFERENCES lm_revision, position INTEGER NOT NULL CHECK(position>0),
    activity_id TEXT NOT NULL REFERENCES lm_activity, minutes INTEGER NOT NULL CHECK(minutes>0),
    prompt TEXT NOT NULL CHECK(trim(prompt)<>''), prompt_en TEXT, notes TEXT,
    PRIMARY KEY(revision_id,position)
);
CREATE TABLE lm_selection (
    revision_id TEXT NOT NULL, position INTEGER NOT NULL,
    resource_id TEXT NOT NULL REFERENCES lm_resource,
    role TEXT NOT NULL CHECK(role IN ('prompt','partner','key','reference')),
    rank INTEGER NOT NULL CHECK(rank>=0),
    PRIMARY KEY(revision_id,position,resource_id,role),
    FOREIGN KEY(revision_id,position) REFERENCES lm_step
);
CREATE TABLE lm_objective (
    revision_id TEXT NOT NULL REFERENCES lm_revision, target_id TEXT NOT NULL REFERENCES lm_target,
    required INTEGER NOT NULL CHECK(required IN (0,1)), PRIMARY KEY(revision_id,target_id)
);
CREATE TABLE lm_meeting (
    id TEXT PRIMARY KEY NOT NULL, course_id TEXT NOT NULL REFERENCES lm_course,
    revision_id TEXT NOT NULL REFERENCES lm_revision, starts_at INTEGER NOT NULL,
    state TEXT NOT NULL CHECK(state IN ('scheduled','running','paused','closed')),
    position INTEGER NOT NULL CHECK(position>0), remaining_sec INTEGER NOT NULL CHECK(remaining_sec>=0),
    FOREIGN KEY(revision_id,position) REFERENCES lm_step
);
CREATE INDEX lm_meeting_order ON lm_meeting(course_id,starts_at);
CREATE TABLE lm_run (
    meeting_id TEXT NOT NULL REFERENCES lm_meeting, position INTEGER NOT NULL,
    seconds INTEGER NOT NULL CHECK(seconds>=0), status TEXT NOT NULL, PRIMARY KEY(meeting_id,position)
);
CREATE TABLE lm_note (
    id TEXT PRIMARY KEY NOT NULL, meeting_id TEXT NOT NULL REFERENCES lm_meeting,
    target_id TEXT REFERENCES lm_target, private_text TEXT NOT NULL CHECK(trim(private_text)<>''),
    public_prompt TEXT, status TEXT NOT NULL CHECK(status IN ('private','queued','used')),
    CHECK(status='private' OR length(trim(coalesce(public_prompt,'')))>0)
);
CREATE TABLE lm_note_link (
    note_id TEXT NOT NULL REFERENCES lm_note, resource_id TEXT NOT NULL REFERENCES lm_resource,
    PRIMARY KEY(note_id,resource_id)
);
CREATE TRIGGER lm_require_publication BEFORE INSERT ON lm_meeting
WHEN (SELECT status FROM lm_revision WHERE id=NEW.revision_id)<>'published'
BEGIN
    SELECT RAISE(ABORT,'Meeting needs a published revision');
END;
CREATE TRIGGER lm_lock_meeting BEFORE UPDATE ON lm_meeting
WHEN OLD.state='closed' OR NEW.revision_id<>OLD.revision_id OR NEW.course_id<>OLD.course_id
BEGIN
    SELECT RAISE(ABORT,'Meeting is locked');
END;
CREATE TRIGGER lm_revision_lock_update BEFORE UPDATE ON lm_revision
WHEN OLD.status='published'
BEGIN
    SELECT RAISE(ABORT,'Frozen record');
END;
CREATE TRIGGER lm_revision_lock_delete BEFORE DELETE ON lm_revision
WHEN OLD.status='published'
BEGIN
    SELECT RAISE(ABORT,'Frozen record');
END;
CREATE TRIGGER lm_step_lock_insert BEFORE INSERT ON lm_step
WHEN (SELECT status FROM lm_revision WHERE id=NEW.revision_id)='published'
BEGIN
    SELECT RAISE(ABORT,'Frozen record');
END;
CREATE TRIGGER lm_step_lock_update BEFORE UPDATE ON lm_step
WHEN (SELECT status FROM lm_revision WHERE id=OLD.revision_id)='published'
  OR (SELECT status FROM lm_revision WHERE id=NEW.revision_id)='published'
BEGIN
    SELECT RAISE(ABORT,'Frozen record');
END;
CREATE TRIGGER lm_step_lock_delete BEFORE DELETE ON lm_step
WHEN (SELECT status FROM lm_revision WHERE id=OLD.revision_id)='published'
BEGIN
    SELECT RAISE(ABORT,'Frozen record');
END;
CREATE TRIGGER lm_selection_lock_insert BEFORE INSERT ON lm_selection
WHEN (SELECT status FROM lm_revision WHERE id=NEW.revision_id)='published'
BEGIN
    SELECT RAISE(ABORT,'Frozen record');
END;
CREATE TRIGGER lm_selection_lock_update BEFORE UPDATE ON lm_selection
WHEN (SELECT status FROM lm_revision WHERE id=OLD.revision_id)='published'
  OR (SELECT status FROM lm_revision WHERE id=NEW.revision_id)='published'
BEGIN
    SELECT RAISE(ABORT,'Frozen record');
END;
CREATE TRIGGER lm_selection_lock_delete BEFORE DELETE ON lm_selection
WHEN (SELECT status FROM lm_revision WHERE id=OLD.revision_id)='published'
BEGIN
    SELECT RAISE(ABORT,'Frozen record');
END;
CREATE TRIGGER lm_objective_lock_insert BEFORE INSERT ON lm_objective
WHEN (SELECT status FROM lm_revision WHERE id=NEW.revision_id)='published'
BEGIN
    SELECT RAISE(ABORT,'Frozen record');
END;
CREATE TRIGGER lm_objective_lock_update BEFORE UPDATE ON lm_objective
WHEN (SELECT status FROM lm_revision WHERE id=OLD.revision_id)='published'
  OR (SELECT status FROM lm_revision WHERE id=NEW.revision_id)='published'
BEGIN
    SELECT RAISE(ABORT,'Frozen record');
END;
CREATE TRIGGER lm_objective_lock_delete BEFORE DELETE ON lm_objective
WHEN (SELECT status FROM lm_revision WHERE id=OLD.revision_id)='published'
BEGIN
    SELECT RAISE(ABORT,'Frozen record');
END;
CREATE TRIGGER lm_run_lock_insert BEFORE INSERT ON lm_run
WHEN (SELECT state FROM lm_meeting WHERE id=NEW.meeting_id)='closed'
BEGIN
    SELECT RAISE(ABORT,'Frozen record');
END;
CREATE TRIGGER lm_run_lock_update BEFORE UPDATE ON lm_run
WHEN (SELECT state FROM lm_meeting WHERE id=OLD.meeting_id)='closed'
  OR (SELECT state FROM lm_meeting WHERE id=NEW.meeting_id)='closed'
BEGIN
    SELECT RAISE(ABORT,'Frozen record');
END;
CREATE TRIGGER lm_run_lock_delete BEFORE DELETE ON lm_run
WHEN (SELECT state FROM lm_meeting WHERE id=OLD.meeting_id)='closed'
BEGIN
    SELECT RAISE(ABORT,'Frozen record');
END;
