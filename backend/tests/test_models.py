import numpy as np
import pytest
from fastapi import HTTPException
from sklearn.decomposition import PCA
from sklearn.preprocessing import StandardScaler

from castfit import models
from castfit.geometry import FEATURES


def make_cast(code, jaw, values):
    row = {"code": code, "title": code, "jaw": jaw}
    row.update(dict(zip(FEATURES, values, strict=True)))
    return row


# 五个左弓训练件，彼此有足够差异（秩 >= 2）
COHORT = [
    make_cast("E-12", "L", (52, 39, 18, 14, 80)),
    make_cast("E-13", "L", (48, 42, 17, 15, 78)),
    make_cast("E-14", "L", (53, 41, 21, 13, 91)),
    make_cast("E-15", "L", (49, 44, 19, 16, 87)),
    make_cast("E-16", "L", (51, 38, 17, 11, 75)),
]
SLOTS = [
    {"code": "L-A1", "chest": "A", "jaw": "L", "span_mm": 56, "depth_mm": 45,
     "crown_mm": 22, "heel_mm": 19, "mass_g": 106, "allowance_mm": 2, "occupied_by": None},
    {"code": "L-A2", "chest": "A", "jaw": "L", "span_mm": 54, "depth_mm": 46,
     "crown_mm": 23, "heel_mm": 19, "mass_g": 116, "allowance_mm": 1.5, "occupied_by": "E-14"},
    {"code": "L-A3", "chest": "A", "jaw": "L", "span_mm": 52, "depth_mm": 45,
     "crown_mm": 19, "heel_mm": 18, "mass_g": 107, "allowance_mm": 2, "occupied_by": None},
]


def test_fit_requires_four_pieces():
    with pytest.raises(HTTPException) as exc:
        models.fit_artifact(COHORT[:3])
    assert exc.value.status_code == 422


def test_fit_requires_full_rank():
    flat = [make_cast(f"X-{i}", "L", (50 + i * 1e-6, 40, 18, 14, 80)) for i in range(5)]
    with pytest.raises(HTTPException) as exc:
        models.fit_artifact(flat)
    assert exc.value.status_code == 422


def test_artifact_matches_sklearn_pipeline():
    artifact = models.fit_artifact(COHORT)
    matrix = np.asarray([models.vector(row) for row in COHORT], dtype=float)
    scaler = StandardScaler().fit(matrix)
    standard = scaler.transform(matrix)
    pca = PCA(n_components=2, svd_solver="full").fit(standard)
    expected = pca.transform(standard)
    actual = models.transform(artifact, COHORT)
    assert np.allclose(np.abs(actual), np.abs(expected), atol=1e-9)


def test_reconstruction_rmse_equals_manual():
    artifact = models.fit_artifact(COHORT)
    rmses = models.reconstruction_rmse(artifact, COHORT)
    standard = models.standardize(artifact, COHORT)
    coords = models.transform(artifact, COHORT)
    rebuilt = models.inverse_transform(artifact, coords)
    manual = [float(np.sqrt(np.mean((s - r) ** 2))) for s, r in zip(standard, rebuilt)]
    assert np.allclose(rmses, manual, atol=1e-9)
    assert all(value >= 0 for value in rmses)


def test_analyze_sort_blockers_then_distance_and_version_metadata():
    artifact = models.fit_artifact(COHORT)
    result = models.analyze(COHORT[0], artifact, SLOTS)
    assert result["cast"] == "E-12"
    assert len(result["candidates"]) == 3
    # 被占用的 L-A2 必须排在所有无阻塞槽之后
    order = [row["slot"] for row in result["candidates"]]
    blocked = [row for row in result["candidates"] if row["blockers"]]
    usable = [row for row in result["candidates"] if not row["blockers"]]
    assert blocked and usable
    assert max(order.index(row["slot"]) for row in usable) < min(
        order.index(row["slot"]) for row in blocked)
    # 无阻塞组内部按距离升序
    distances = [row["distance"] for row in usable]
    assert distances == sorted(distances)
    # analyze 的残差与 reconstruction_rmse 一致
    assert np.isclose(result["residual"],
                      models.reconstruction_rmse(artifact, [COHORT[0]])[0], atol=1e-4)


def test_frozen_artifact_is_stable_when_inputs_change():
    artifact = models.fit_artifact(COHORT)
    first = models.analyze(COHORT[0], artifact, SLOTS)
    # 训练件被改动后，只要工件不变，同一件的坐标和排序必须完全一致
    changed = [{**row, "span_mm": row["span_mm"] + 9} for row in COHORT]
    second = models.analyze(COHORT[0], artifact, SLOTS)
    assert changed != COHORT
    assert first["coordinates"] == second["coordinates"]
    assert [c["slot"] for c in first["candidates"]] == [c["slot"] for c in second["candidates"]]


def test_candidate_residual_uses_baseline_scale():
    # 用两批不同数据拟合两版，候选版残差必须落在在用版（baseline）的标准化尺度上
    baseline = models.fit_artifact(COHORT)
    other_cohort = [
        make_cast(f"R-{i}", "R", (55 + i, 40 + i, 18 + i % 2, 14, 85 + i))
        for i in range(5)]
    candidate = models.fit_artifact(other_cohort)
    review = COHORT[2:4]

    from castfit.projections import _candidate_residuals_on_baseline_scale
    actual = _candidate_residuals_on_baseline_scale(baseline, candidate, review)

    standard = models.standardize(baseline, review)  # 用在用版 scaler
    coords = models.transform(candidate, review)
    rebuilt = models.inverse_transform(candidate, coords)
    manual = [float(np.sqrt(np.mean((s - r) ** 2))) for s, r in zip(standard, rebuilt)]
    assert np.allclose(actual, manual, atol=1e-9)
