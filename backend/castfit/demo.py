import json

from castfit import models
from castfit.stores import CAST_COLUMNS, SEAL_COLUMNS, SLOT_COLUMNS, find, insert


def put(db, table, columns, values):
    row = dict(zip(columns, values, strict=True))
    if not find(db, table, row["code"]):
        insert(db, table, columns, row)


def _put_seed_projection(db, jaw):
    """为演示数据补齐首版投影：训成即启用，无需复核件。"""
    if db.one("SELECT code FROM projection_versions WHERE jaw=%s AND status='active'", (jaw,)):
        return
    cohort = db.all(
        "SELECT * FROM teaching_casts WHERE jaw=%s ORDER BY code", (jaw,))
    artifact = models.fit_artifact(cohort)
    count = db.one("SELECT COUNT(*) AS n FROM projection_versions WHERE jaw=%s", (jaw,))["n"]
    code = f"{jaw}-P{count + 1:02d}"
    db.execute(
        "INSERT INTO jaw_states(jaw, active_version) VALUES (%s,%s) "
        "ON DUPLICATE KEY UPDATE active_version=VALUES(active_version)"
        if db.connection.__class__.__module__.startswith("pymysql") else
        "INSERT INTO jaw_states(jaw, active_version) VALUES (%s,%s) "
        "ON CONFLICT (jaw) DO UPDATE SET active_version=EXCLUDED.active_version",
        (jaw, code))
    db.execute(
        "INSERT INTO projection_versions(code,jaw,status,parent_version,active_at_submit,artifact)"
        " VALUES (%s,%s,'active',NULL,NULL,%s)",
        (code, jaw, json.dumps(artifact)))
    for row in cohort:
        db.execute(
            "INSERT INTO projection_training_sets"
            "(version_code,cast_code,role,span_mm,depth_mm,crown_mm,heel_mm,mass_g)"
            " VALUES (%s,%s,'train',%s,%s,%s,%s,%s)",
            (code, row["code"], row["span_mm"], row["depth_mm"], row["crown_mm"],
             row["heel_mm"], row["mass_g"]))


def seed(db):
    for row in (
        ("E-12", "左弓拥挤示教", "L", 52, 39, 18, 14, 80),
        ("E-13", "左弓旋转示教", "L", 48, 42, 17, 15, 78),
        ("E-14", "左弓间隙复现", "L", 53, 41, 21, 13, 91),
        ("E-15", "左弓基台模型", "L", 49, 44, 19, 16, 87),
        ("E-16", "左弓扭转示教", "L", 51, 38, 17, 11, 75),
        ("E-21", "右弓透明对照", "R", 57, 42, 19, 14, 88),
        ("E-22", "右弓石膏前牙", "R", 50, 37, 17, 16, 82),
        ("E-23", "右弓后牙功能", "R", 51, 45, 18, 12, 96),
        ("E-24", "右弓支座练习", "R", 48, 43, 20, 15, 89),
    ):
        put(db, "teaching_casts", CAST_COLUMNS, row)
    for row in (
        ("L-A1", "讲具箱 A", "L", 56, 45, 22, 19, 106, 2),
        ("L-A2", "讲具箱 A", "L", 54, 46, 23, 19, 116, 1.5),
        ("L-A3", "讲具箱 A", "L", 52, 45, 19, 18, 107, 2),
        ("L-B1", "补充箱 B", "L", 60, 49, 24, 21, 110, 3),
        ("R-A4", "讲具箱 A", "R", 61, 46, 23, 18, 114, 2),
        ("R-B2", "补充箱 B", "R", 58, 50, 24, 22, 117, 2),
    ):
        put(db, "foam_slots", SLOT_COLUMNS, row)
    put(db, "fill_seals", SEAL_COLUMNS,
        ("SEAL-E-21", "E-21", "R-A4", None, "sealed", "北枝流动讲座 09:00"))
    put(db, "fill_seals", SEAL_COLUMNS,
        ("SEAL-E-14", "E-14", "L-A2", None, "staged", "东城职校 14:30"))
    _put_seed_projection(db, "L")
    _put_seed_projection(db, "R")
    return {table: db.one(f"SELECT COUNT(*) AS n FROM {table}")["n"]
            for table in ("teaching_casts", "foam_slots", "fill_seals")}
