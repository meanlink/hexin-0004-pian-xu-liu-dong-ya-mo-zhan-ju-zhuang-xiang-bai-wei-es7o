CREATE TABLE IF NOT EXISTS jaw_states (
    jaw VARCHAR(1) PRIMARY KEY CHECK (jaw IN ('L','R')),
    active_version VARCHAR(40)
);
CREATE TABLE IF NOT EXISTS projection_versions (
    code VARCHAR(40) PRIMARY KEY,
    jaw VARCHAR(1) NOT NULL CHECK (jaw IN ('L','R')),
    status VARCHAR(12) NOT NULL CHECK (status IN ('pending','active','rejected','superseded','failed')),
    parent_version VARCHAR(40),
    active_at_submit VARCHAR(40),
    artifact TEXT,
    review_report TEXT,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (parent_version) REFERENCES projection_versions(code)
);
CREATE TABLE IF NOT EXISTS projection_training_sets (
    version_code VARCHAR(40) NOT NULL,
    cast_code VARCHAR(30) NOT NULL,
    role VARCHAR(7) NOT NULL CHECK (role IN ('train','review')),
    span_mm DOUBLE NOT NULL,
    depth_mm DOUBLE NOT NULL,
    crown_mm DOUBLE NOT NULL,
    heel_mm DOUBLE NOT NULL,
    mass_g DOUBLE NOT NULL,
    PRIMARY KEY (version_code, cast_code, role),
    FOREIGN KEY (version_code) REFERENCES projection_versions(code) ON DELETE CASCADE,
    FOREIGN KEY (cast_code) REFERENCES teaching_casts(code)
);
