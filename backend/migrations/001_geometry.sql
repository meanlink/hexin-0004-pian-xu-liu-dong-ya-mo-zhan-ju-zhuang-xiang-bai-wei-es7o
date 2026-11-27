CREATE TABLE IF NOT EXISTS teaching_casts (
    code VARCHAR(30) PRIMARY KEY,
    title VARCHAR(100) NOT NULL,
    jaw VARCHAR(1) NOT NULL CHECK (jaw IN ('L','R')),
    span_mm DOUBLE NOT NULL CHECK (span_mm > 0),
    depth_mm DOUBLE NOT NULL CHECK (depth_mm > 0),
    crown_mm DOUBLE NOT NULL CHECK (crown_mm > 0),
    heel_mm DOUBLE NOT NULL CHECK (heel_mm > 0),
    mass_g DOUBLE NOT NULL CHECK (mass_g > 0)
);
CREATE TABLE IF NOT EXISTS foam_slots (
    code VARCHAR(30) PRIMARY KEY,
    chest VARCHAR(50) NOT NULL,
    jaw VARCHAR(1) NOT NULL CHECK (jaw IN ('L','R')),
    span_mm DOUBLE NOT NULL CHECK (span_mm > 0),
    depth_mm DOUBLE NOT NULL CHECK (depth_mm > 0),
    crown_mm DOUBLE NOT NULL CHECK (crown_mm > 0),
    heel_mm DOUBLE NOT NULL CHECK (heel_mm > 0),
    mass_g DOUBLE NOT NULL CHECK (mass_g > 0),
    allowance_mm DOUBLE NOT NULL CHECK (allowance_mm BETWEEN 0.5 AND 8)
);
