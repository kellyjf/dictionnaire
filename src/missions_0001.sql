-- Phase 1. Only the importer installs these objects, never application startup.
CREATE TABLE lm_migration (
    version INTEGER PRIMARY KEY,
    digest TEXT NOT NULL,
    applied_at INTEGER NOT NULL
);
CREATE TABLE lm_import (
    id TEXT PRIMARY KEY NOT NULL,
    source TEXT NOT NULL,
    digest TEXT NOT NULL,
    imported_at INTEGER NOT NULL,
    counts_json TEXT NOT NULL,
    UNIQUE(source, digest)
);
CREATE TABLE lm_resource (
    id TEXT PRIMARY KEY NOT NULL,
    kind TEXT NOT NULL,
    origin TEXT NOT NULL,
    source_key TEXT NOT NULL,
    label_fr TEXT NOT NULL,
    label_en TEXT,
    digest TEXT NOT NULL,
    state TEXT NOT NULL DEFAULT 'pending' CHECK(state IN ('pending','approved','rejected')),
    release_ok INTEGER NOT NULL DEFAULT 0 CHECK(release_ok IN (0,1)),
    retired INTEGER NOT NULL DEFAULT 0 CHECK(retired IN (0,1)),
    UNIQUE(kind, origin, source_key)
);
CREATE INDEX lm_catalog ON lm_resource(kind, state, retired);
CREATE TABLE lm_override (
    resource_id TEXT PRIMARY KEY NOT NULL REFERENCES lm_resource,
    base_digest TEXT NOT NULL,
    edits_json TEXT NOT NULL,
    reviewer TEXT,
    checked_at INTEGER
);
CREATE VIEW lm_conflict AS
SELECT r.id, r.kind, r.origin, r.source_key, o.base_digest, r.digest
FROM lm_resource r JOIN lm_override o ON r.id=o.resource_id
WHERE o.base_digest<>r.digest OR r.retired=1;

-- Source review lives in the mirror. Release requires an independent local decision.
CREATE VIEW lm_release_eligible AS
SELECT r.id, r.kind, r.origin, r.source_key FROM lm_resource r
WHERE r.state='approved' AND r.release_ok=1 AND r.retired=0
AND NOT EXISTS (SELECT 1 FROM lm_conflict c WHERE c.id=r.id);

CREATE TABLE lm_atlas_family (
    id TEXT PRIMARY KEY NOT NULL, position INTEGER NOT NULL UNIQUE,
    title_fr TEXT NOT NULL, title_en TEXT NOT NULL, question_fr TEXT NOT NULL,
    question_en TEXT NOT NULL, introduction_fr TEXT NOT NULL, introduction_en TEXT NOT NULL,
    diagram_svg TEXT NOT NULL, source_json TEXT NOT NULL
);
CREATE TABLE lm_atlas_construction (
    id TEXT PRIMARY KEY NOT NULL, kind TEXT NOT NULL, title_fr TEXT NOT NULL,
    title_en TEXT, notes_fr TEXT, source_json TEXT NOT NULL
);
CREATE TABLE lm_atlas_slot (
    construction_id TEXT NOT NULL REFERENCES lm_atlas_construction,
    slot_id TEXT NOT NULL, position INTEGER NOT NULL, role_fr TEXT NOT NULL,
    role_en TEXT, complement_type TEXT, PRIMARY KEY(construction_id,slot_id)
);
CREATE TABLE lm_atlas_slot_order (
    construction_id TEXT NOT NULL, variant INTEGER NOT NULL, position INTEGER NOT NULL,
    slot_id TEXT NOT NULL, PRIMARY KEY(construction_id,variant,position),
    FOREIGN KEY(construction_id,slot_id) REFERENCES lm_atlas_slot
);
CREATE TABLE lm_atlas_context (
    id TEXT PRIMARY KEY NOT NULL, family_id TEXT NOT NULL REFERENCES lm_atlas_family,
    construction_id TEXT NOT NULL REFERENCES lm_atlas_construction,
    position INTEGER NOT NULL, title_fr TEXT NOT NULL, title_en TEXT NOT NULL,
    UNIQUE(family_id,position)
);
CREATE TABLE lm_atlas_sense (
    id TEXT PRIMARY KEY NOT NULL, family_id TEXT NOT NULL REFERENCES lm_atlas_family,
    connector_fr TEXT NOT NULL, nuance_fr TEXT NOT NULL, nuance_en TEXT NOT NULL,
    priority TEXT NOT NULL, review_status TEXT NOT NULL, source_json TEXT NOT NULL
);
CREATE TABLE lm_atlas_use (
    id TEXT PRIMARY KEY NOT NULL, sense_id TEXT NOT NULL REFERENCES lm_atlas_sense,
    construction_id TEXT NOT NULL REFERENCES lm_atlas_construction,
    context_id TEXT NOT NULL REFERENCES lm_atlas_context, position INTEGER NOT NULL,
    register TEXT, register_source TEXT, gloss_en TEXT NOT NULL, review_status TEXT NOT NULL,
    source_json TEXT NOT NULL, UNIQUE(context_id,position)
);
CREATE TABLE lm_atlas_translation (
    id TEXT PRIMARY KEY NOT NULL, use_id TEXT NOT NULL REFERENCES lm_atlas_use,
    position INTEGER NOT NULL, text_en TEXT NOT NULL, source_json TEXT NOT NULL
);
CREATE TABLE lm_atlas_restriction (
    use_id TEXT NOT NULL REFERENCES lm_atlas_use, position INTEGER NOT NULL,
    slot_id TEXT NOT NULL, complement TEXT NOT NULL,
    force TEXT NOT NULL CHECK(force IN ('required','typical','inapplicable')),
    mood TEXT, source_json TEXT NOT NULL, PRIMARY KEY(use_id,position)
);
CREATE TABLE lm_atlas_example (
    id TEXT PRIMARY KEY NOT NULL, use_id TEXT NOT NULL REFERENCES lm_atlas_use,
    is_preferred INTEGER NOT NULL CHECK(is_preferred IN (0,1)),
    sentence_fr TEXT NOT NULL, sentence_en TEXT NOT NULL, review_status TEXT NOT NULL,
    source_json TEXT NOT NULL
);
CREATE TABLE lm_atlas_example_segment (
    example_id TEXT NOT NULL REFERENCES lm_atlas_example, position INTEGER NOT NULL,
    slot_id TEXT NOT NULL, text_fr TEXT NOT NULL, text_en TEXT, PRIMARY KEY(example_id,position)
);
CREATE TABLE lm_atlas_annotation (
    use_id TEXT PRIMARY KEY NOT NULL REFERENCES lm_atlas_use,
    cecr TEXT CHECK(cecr IN ('A','B','C')),
    conversational_utility INTEGER CHECK(conversational_utility BETWEEN 1 AND 5),
    evidence TEXT NOT NULL CHECK(trim(evidence)<>'')
);
CREATE TABLE lm_atlas_channel (
    use_id TEXT NOT NULL REFERENCES lm_atlas_use,
    channel TEXT NOT NULL CHECK(channel IN ('oral','written')),
    evidence TEXT NOT NULL, PRIMARY KEY(use_id,channel)
);
CREATE TABLE lm_atlas_tag (
    use_id TEXT NOT NULL REFERENCES lm_atlas_use,
    tag TEXT NOT NULL CHECK(trim(tag)<>''), PRIMARY KEY(use_id,tag)
);
CREATE VIEW lm_atlas_usage AS
SELECT u.*, s.connector_fr, s.nuance_fr, s.nuance_en, s.priority,
       f.id AS family_id, f.title_fr AS family_fr, f.position AS family_position,
       c.title_fr AS context_fr, c.position AS context_position,
       a.cecr, CASE WHEN s.priority='A2/B1' THEN 'A2/B1' END AS cecr_hint,
       a.conversational_utility, e.sentence_fr, e.sentence_en, e.review_status AS example_status
FROM lm_atlas_use u JOIN lm_atlas_sense s ON s.id=u.sense_id
JOIN lm_atlas_context c ON c.id=u.context_id JOIN lm_atlas_family f ON f.id=c.family_id
JOIN lm_atlas_example e ON e.use_id=u.id AND e.is_preferred=1
LEFT JOIN lm_atlas_annotation a ON a.use_id=u.id;

CREATE TABLE lm_mission (
    resource_id TEXT PRIMARY KEY NOT NULL REFERENCES lm_resource,
    context_id TEXT NOT NULL REFERENCES lm_resource,
    goal_fr TEXT NOT NULL, goal_en TEXT, finish TEXT
);
CREATE TABLE lm_turn (
    mission_id TEXT NOT NULL REFERENCES lm_mission, branch TEXT NOT NULL,
    position INTEGER NOT NULL, speaker TEXT NOT NULL,
    prompt_fr TEXT NOT NULL, prompt_en TEXT, next_json TEXT NOT NULL,
    PRIMARY KEY(mission_id,branch,position)
);
CREATE TABLE lm_frame (
    resource_id TEXT PRIMARY KEY NOT NULL REFERENCES lm_resource,
    starter_id TEXT REFERENCES lm_resource, stem_fr TEXT NOT NULL, stem_en TEXT,
    slot_kind TEXT, form_en TEXT, max_tokens INTEGER, icon TEXT
);
CREATE TABLE lm_ending (
    frame_id TEXT NOT NULL REFERENCES lm_frame, position INTEGER NOT NULL,
    example_id TEXT REFERENCES lm_resource, text_fr TEXT NOT NULL, text_en TEXT,
    form TEXT, marker_json TEXT NOT NULL, context_fr TEXT, context_en TEXT, connector_code TEXT,
    use_id TEXT REFERENCES lm_atlas_use, tail_fr TEXT, tail_en TEXT,
    PRIMARY KEY(frame_id,position)
);
CREATE TABLE lm_pattern_row (
    mission_id TEXT NOT NULL REFERENCES lm_mission,
    row_number INTEGER NOT NULL CHECK(row_number BETWEEN 1 AND 12),
    pattern_id TEXT NOT NULL REFERENCES lm_frame,
    PRIMARY KEY(mission_id,row_number)
);
