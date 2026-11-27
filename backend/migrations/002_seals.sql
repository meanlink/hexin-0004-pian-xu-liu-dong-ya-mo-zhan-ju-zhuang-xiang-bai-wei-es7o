CREATE TABLE IF NOT EXISTS fill_seals (
    code VARCHAR(40) PRIMARY KEY,
    cast_code VARCHAR(30) NOT NULL UNIQUE,
    slot_code VARCHAR(30) UNIQUE,
    previous_slot VARCHAR(30),
    state VARCHAR(9) NOT NULL CHECK (state IN ('staged','sealed','released')),
    site VARCHAR(100) NOT NULL,
    updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CHECK ((slot_code IS NULL AND state='released') OR (slot_code IS NOT NULL AND state<>'released')),
    FOREIGN KEY (cast_code) REFERENCES teaching_casts(code),
    FOREIGN KEY (slot_code) REFERENCES foam_slots(code),
    FOREIGN KEY (previous_slot) REFERENCES foam_slots(code)
);
