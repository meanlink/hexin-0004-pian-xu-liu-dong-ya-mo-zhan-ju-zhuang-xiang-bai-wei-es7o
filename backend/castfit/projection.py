import numpy as np
from fastapi import HTTPException
from sklearn.decomposition import PCA
from sklearn.preprocessing import StandardScaler

from castfit.geometry import DIMENSIONS, FEATURES, blockers, clearances
from castfit.stores import all_slots, require
from infra.db import tx


def vector(row):
    return [row[key] for key in FEATURES]


def slot_target(slot):
    return [slot[key] - slot["allowance_mm"] for key in DIMENSIONS] + [slot["mass_g"] * .8]


def analyze(cast, cohort, slots):
    if len(cohort) < 4:
        raise HTTPException(422, "至少需要四件同向已测复制件训练形态投影")
    dimensions = np.asarray([vector(row) for row in cohort], dtype=float)
    scaler = StandardScaler().fit(dimensions)
    standard = scaler.transform(dimensions)
    if np.linalg.matrix_rank(standard) < 2:
        raise HTTPException(422, "同向复制件形态差异不足，无法计算两个独立主成分")
    model = PCA(n_components=2, svd_solver="full").fit(standard)
    scaled = scaler.transform([vector(cast)])
    projected = model.transform(scaled)
    reconstructed = model.inverse_transform(projected)
    error = float(np.sqrt(np.mean((scaled - reconstructed) ** 2)))
    results = []
    for slot in slots:
        center = model.transform(scaler.transform([slot_target(slot)]))
        distance = float(np.linalg.norm(projected - center))
        issues = blockers(cast, slot, occupied=bool(slot["occupied_by"]))
        results.append({"slot": slot["code"], "chest": slot["chest"],
                        "distance": round(distance, 4), "clearance": clearances(cast, slot),
                        "blockers": issues})
    results.sort(key=lambda row: (bool(row["blockers"]), row["distance"], row["slot"]))
    return {"cast": cast["code"], "cohort": len(cohort),
            "explained": [round(float(value), 4) for value in model.explained_variance_ratio_],
            "coordinates": [round(float(value), 4) for value in projected[0]],
            "residual": round(error, 4), "candidates": results}


def fit_slots(payload):
    with tx() as db:
        cast = require(db, "teaching_casts", payload["cast"])
        cohort = db.all("SELECT * FROM teaching_casts WHERE jaw=%s ORDER BY code", (cast["jaw"],))
        return analyze(cast, cohort, all_slots(db))
