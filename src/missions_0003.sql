-- Reviewed teaching relationships stay independent of the source mirror.
CREATE TABLE lm_edge (
    from_id TEXT NOT NULL REFERENCES lm_resource,
    relation TEXT NOT NULL,
    to_id TEXT NOT NULL REFERENCES lm_resource,
    weight INTEGER NOT NULL CHECK(weight BETWEEN 1 AND 3),
    reason TEXT NOT NULL CHECK(trim(reason)<>''),
    reason_en TEXT,
    state TEXT NOT NULL CHECK(state IN ('pending','approved','rejected')),
    PRIMARY KEY(from_id, relation, to_id),
    CHECK(from_id<>to_id)
);
CREATE INDEX lm_edge_reverse ON lm_edge(to_id,relation);
CREATE TABLE lm_target (
    id TEXT PRIMARY KEY NOT NULL,
    resource_id TEXT NOT NULL REFERENCES lm_resource,
    skill TEXT NOT NULL CHECK(skill IN ('recognition','recall','production','form','pronunciation')),
    criterion TEXT NOT NULL,
    situation_id TEXT REFERENCES lm_resource
);
CREATE TABLE lm_level (
    resource_id TEXT NOT NULL REFERENCES lm_resource,
    scheme TEXT NOT NULL,
    value TEXT NOT NULL,
    evidence TEXT NOT NULL,
    PRIMARY KEY(resource_id,scheme)
);
CREATE TABLE lm_activity (
    resource_id TEXT PRIMARY KEY NOT NULL REFERENCES lm_resource,
    minutes INTEGER NOT NULL CHECK(minutes>0),
    min_people INTEGER NOT NULL CHECK(min_people>0),
    max_people INTEGER CHECK(max_people>=min_people),
    roles_json TEXT NOT NULL,
    materials_json TEXT NOT NULL,
    steps_json TEXT NOT NULL,
    finish TEXT NOT NULL
);
CREATE TABLE lm_catalog_revision (singleton INTEGER PRIMARY KEY CHECK(singleton=1), version INTEGER NOT NULL);
INSERT INTO lm_catalog_revision VALUES (1,0);
CREATE TRIGGER lm_resource_insert AFTER INSERT ON lm_resource
BEGIN
    UPDATE lm_catalog_revision SET version=version+1 WHERE singleton=1;
END;
CREATE TRIGGER lm_resource_update AFTER UPDATE ON lm_resource
BEGIN
    UPDATE lm_catalog_revision SET version=version+1 WHERE singleton=1;
END;
CREATE TRIGGER lm_resource_delete AFTER DELETE ON lm_resource
BEGIN
    UPDATE lm_catalog_revision SET version=version+1 WHERE singleton=1;
END;
CREATE TRIGGER lm_edge_insert AFTER INSERT ON lm_edge
BEGIN
    UPDATE lm_catalog_revision SET version=version+1 WHERE singleton=1;
END;
CREATE TRIGGER lm_edge_update AFTER UPDATE ON lm_edge
BEGIN
    UPDATE lm_catalog_revision SET version=version+1 WHERE singleton=1;
END;
CREATE TRIGGER lm_edge_delete AFTER DELETE ON lm_edge
BEGIN
    UPDATE lm_catalog_revision SET version=version+1 WHERE singleton=1;
END;
CREATE TRIGGER lm_override_insert AFTER INSERT ON lm_override
BEGIN
    UPDATE lm_catalog_revision SET version=version+1 WHERE singleton=1;
END;
CREATE TRIGGER lm_override_update AFTER UPDATE ON lm_override
BEGIN
    UPDATE lm_catalog_revision SET version=version+1 WHERE singleton=1;
END;
CREATE TRIGGER lm_override_delete AFTER DELETE ON lm_override
BEGIN
    UPDATE lm_catalog_revision SET version=version+1 WHERE singleton=1;
END;
CREATE TRIGGER lm_import_insert AFTER INSERT ON lm_import
BEGIN
    UPDATE lm_catalog_revision SET version=version+1 WHERE singleton=1;
END;
CREATE TRIGGER lm_import_update AFTER UPDATE ON lm_import
BEGIN
    UPDATE lm_catalog_revision SET version=version+1 WHERE singleton=1;
END;
CREATE TRIGGER lm_import_delete AFTER DELETE ON lm_import
BEGIN
    UPDATE lm_catalog_revision SET version=version+1 WHERE singleton=1;
END;
CREATE TRIGGER lm_level_insert AFTER INSERT ON lm_level
BEGIN
    UPDATE lm_catalog_revision SET version=version+1 WHERE singleton=1;
END;
CREATE TRIGGER lm_level_update AFTER UPDATE ON lm_level
BEGIN
    UPDATE lm_catalog_revision SET version=version+1 WHERE singleton=1;
END;
CREATE TRIGGER lm_level_delete AFTER DELETE ON lm_level
BEGIN
    UPDATE lm_catalog_revision SET version=version+1 WHERE singleton=1;
END;
