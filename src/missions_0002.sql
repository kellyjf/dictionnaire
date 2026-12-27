-- Local editorial decisions, independent of Atlas refresh and source row order.
CREATE TABLE lm_sense_nuance (
    sense_id INTEGER NOT NULL REFERENCES sens(id),
    group_id INTEGER NOT NULL REFERENCES groupes(id),
    member_key TEXT NOT NULL,
    evidence TEXT NOT NULL,
    PRIMARY KEY (sense_id, group_id, member_key)
);
CREATE INDEX lm_by_member ON lm_sense_nuance(group_id, member_key);

CREATE TABLE lm_difficulty_rule (
    book TEXT NOT NULL,
    heading TEXT NOT NULL,
    section INTEGER NOT NULL CHECK(section >= 0),
    excerpt_digest TEXT NOT NULL,
    rule_id INTEGER NOT NULL REFERENCES rules(id),
    rule_digest TEXT NOT NULL,
    state TEXT NOT NULL CHECK(state IN ('pending','approved','rejected')),
    PRIMARY KEY (book, heading, section, excerpt_digest, rule_id)
);
CREATE INDEX lm_by_rule ON lm_difficulty_rule(rule_id);
