"""形态投影工件：标准化器与两主成分 PCA 的纯数据封装。

工件只保存 numpy 数组，以 JSON 落库，不依赖 sklearn 对象或 pickle，
因此历史版本可以在任意 worker 上复算，且与数据库引擎无关。
"""
import json

import numpy as np
from fastapi import HTTPException
from sklearn.decomposition import PCA
from sklearn.preprocessing import StandardScaler

from castfit.geometry import DIMENSIONS, FEATURES, blockers, clearances
from castfit.stores import all_slots

RESIDUAL_TOLERANCE = 1e-9


def vector(row):
    if isinstance(row, dict):
        return [row[key] for key in FEATURES]
    return list(row)


def slot_target(slot):
    return [slot[key] - slot["allowance_mm"] for key in DIMENSIONS] + [slot["mass_g"] * .8]


def fit_artifact(cohort):
    """用训练件快照拟合标准化器与两个主成分，返回可 JSON 序列化的工件。"""
    if len(cohort) < 4:
        raise HTTPException(422, "至少需要四件同向已测复制件训练形态投影")
    dimensions = np.asarray([vector(row) for row in cohort], dtype=float)
    scaler = StandardScaler().fit(dimensions)
    standard = scaler.transform(dimensions)
    if np.linalg.matrix_rank(standard) < 2:
        raise HTTPException(422, "同向复制件形态差异不足，无法计算两个独立主成分")
    model = PCA(n_components=2, svd_solver="full").fit(standard)
    return {
        "mean": scaler.mean_.tolist(),
        "scale": scaler.scale_.tolist(),
        "components": model.components_.tolist(),
        "pca_mean": model.mean_.tolist(),
        "explained": [round(float(value), 6) for value in model.explained_variance_ratio_],
    }


def standardize(artifact, rows):
    """按工件的标准化尺度把五维特征转成标准分。"""
    mean = np.asarray(artifact["mean"], dtype=float)
    scale = np.asarray(artifact["scale"], dtype=float)
    return (np.asarray([vector(row) for row in rows], dtype=float) - mean) / scale


def transform(artifact, rows):
    """按工件的标准化尺度投影，返回两维坐标。"""
    standard = standardize(artifact, rows)
    components = np.asarray(artifact["components"], dtype=float)
    pca_mean = np.asarray(artifact["pca_mean"], dtype=float)
    return (standard - pca_mean) @ components.T


def inverse_transform(artifact, coordinates):
    components = np.asarray(artifact["components"], dtype=float)
    pca_mean = np.asarray(artifact["pca_mean"], dtype=float)
    return coordinates @ components + pca_mean


def reconstruction_rmse(artifact, rows):
    """按给定工件（在用版）的标准化尺度计算逐件重建残差（标准化五维 RMSE）。"""
    standard = standardize(artifact, rows)
    coordinates = transform(artifact, rows)
    reconstructed = inverse_transform(artifact, coordinates)
    return [round(float(np.sqrt(np.mean((std - rec) ** 2))), 6)
            for std, rec in zip(standard, reconstructed, strict=True)]


def analyze(cast, artifact, slots):
    """用固定版本工件完成单件托槽比对，距离与排序都绑定该投影版。"""
    scaled = standardize(artifact, [cast])
    projected = transform(artifact, [cast])
    reconstructed = inverse_transform(artifact, projected)
    error = float(np.sqrt(np.mean((scaled - reconstructed) ** 2)))
    results = []
    slot_centers = transform(artifact, [slot_target(slot) for slot in slots])
    for slot, center in zip(slots, slot_centers, strict=True):
        distance = float(np.linalg.norm(projected[0] - center))
        issues = blockers(cast, slot, occupied=bool(slot["occupied_by"]))
        results.append({"slot": slot["code"], "chest": slot["chest"],
                        "distance": round(distance, 4), "clearance": clearances(cast, slot),
                        "blockers": issues})
    results.sort(key=lambda row: (bool(row["blockers"]), row["distance"], row["slot"]))
    return {"cast": cast["code"], "coordinates": [round(float(value), 4) for value in projected[0]],
            "residual": round(error, 4), "candidates": results}


def analyze_stored(db, cast_code, version):
    """读取锁定版本的工件并完成比对，训练件变动不再影响本次结果。"""
    cast = db.one("SELECT * FROM teaching_casts WHERE code=%s", (cast_code,))
    if not cast:
        raise HTTPException(404, f"编号 {cast_code} 无记录")
    artifact = json.loads(version["artifact"])
    result = analyze(cast, artifact, all_slots(db))
    result["projection_version"] = version["code"]
    result["jaw"] = version["jaw"]
    result["explained"] = artifact["explained"]
    return result
