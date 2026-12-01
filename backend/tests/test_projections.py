import json

import pytest
from fastapi import HTTPException

from castfit import models, projections
from castfit import projection as fit_module
from castfit import catalogue
from castfit.geometry import FEATURES
from tests.fakedb import FakeSession, FakeTx

SLOTS = [
    {"code": "L-A1", "chest": "A", "jaw": "L", "span_mm": 56, "depth_mm": 45,
     "crown_mm": 22, "heel_mm": 19, "mass_g": 106, "allowance_mm": 2, "occupied_by": None},
    {"code": "L-A2", "chest": "A", "jaw": "L", "span_mm": 54, "depth_mm": 46,
     "crown_mm": 23, "heel_mm": 19, "mass_g": 116, "allowance_mm": 1.5, "occupied_by": "E-14"},
]


def cast(code, jaw, values):
    row = {"code": code, "title": code, "jaw": jaw}
    row.update(dict(zip(FEATURES, values, strict=True)))
    return row


L_CASTS = [
    cast("E-12", "L", (52, 39, 18, 14, 80)),
    cast("E-13", "L", (48, 42, 17, 15, 78)),
    cast("E-14", "L", (53, 41, 21, 13, 91)),
    cast("E-15", "L", (49, 44, 19, 16, 87)),
    cast("E-16", "L", (51, 38, 17, 11, 75)),
]
R_CASTS = [
    cast("E-21", "R", (57, 42, 19, 14, 88)),
    cast("E-22", "R", (50, 37, 17, 16, 82)),
    cast("E-23", "R", (51, 45, 18, 12, 96)),
    cast("E-24", "R", (48, 43, 20, 15, 89)),
]
EXTRA_REVIEW = cast("E-17", "L", (50, 40, 18, 13, 82))
L_CODES = [row["code"] for row in L_CASTS]
R_CODES = [row["code"] for row in R_CASTS]


@pytest.fixture
def env(monkeypatch):
    session = FakeSession()
    for row in [*L_CASTS, *R_CASTS, EXTRA_REVIEW]:
        session.tables["teaching_casts"][row["code"]] = dict(row)
    fake_tx = FakeTx(session)
    monkeypatch.setattr(projections, "tx", fake_tx)
    monkeypatch.setattr(fit_module, "tx", fake_tx)
    monkeypatch.setattr(catalogue, "tx", fake_tx)
    monkeypatch.setattr(models, "all_slots", lambda db: SLOTS)
    jobs = []
    monkeypatch.setattr(projections, "enqueue",
                        lambda kind, payload: (jobs.append((kind, payload)) or f"JOB-{len(jobs)}"))
    monkeypatch.setattr(catalogue, "enqueue",
                        lambda kind, payload: (jobs.append((kind, payload)) or f"JOB-{len(jobs)}"))
    return {"session": session, "jobs": jobs}


def versions(session):
    return session.tables["projection_versions"]


def active_of(session, jaw):
    return session.tables["jaw_states"][jaw]["active_version"]


# ---------------------------------------------------------------- 首版
def test_first_version_activates_immediately_without_review(env):
    session = env["session"]
    reply = projections.queue_retrain(
        {"jaw": "L", "train_codes": L_CODES, "review_codes": []})
    assert reply["job_id"] == "JOB-1"
    pending = versions(session)["L-P01"]
    assert pending["status"] == "pending"
    assert pending["active_at_submit"] is None
    # 排队即快照锁定训练件
    snapped = session.all(
        "SELECT * FROM projection_training_sets WHERE version_code=%s AND role='train'",
        ("L-P01",))
    assert [row["cast_code"] for row in snapped] == L_CODES

    outcome = projections.run_retrain({"version": "L-P01"})
    assert outcome["outcome"] == "active" and outcome["reviewed"] == 0
    assert active_of(session, "L") == "L-P01"
    assert versions(session)["L-P01"]["status"] == "active"
    assert json.loads(versions(session)["L-P01"]["artifact"])["components"]


def test_default_training_set_is_all_same_jaw_casts(env):
    session = env["session"]
    projections.queue_retrain({"jaw": "R", "train_codes": [], "review_codes": []})
    snapped = session.all(
        "SELECT * FROM projection_training_sets WHERE version_code=%s AND role='train'",
        ("R-P01",))
    assert [row["cast_code"] for row in snapped] == R_CODES


# ------------------------------------------------ 排队校验
def test_retrain_without_review_after_first_version_rejected(env):
    projections.queue_retrain({"jaw": "L", "train_codes": L_CODES, "review_codes": []})
    projections.run_retrain({"version": "L-P01"})
    with pytest.raises(HTTPException) as exc:
        projections.queue_retrain({"jaw": "L", "train_codes": L_CODES, "review_codes": []})
    assert exc.value.status_code == 422


def test_review_cannot_overlap_training(env):
    with pytest.raises(HTTPException) as exc:
        projections.queue_retrain(
            {"jaw": "L", "train_codes": L_CODES, "review_codes": ["E-12"]})
    assert exc.value.status_code == 422


def test_cross_jaw_codes_rejected(env):
    with pytest.raises(HTTPException) as exc:
        projections.queue_retrain(
            {"jaw": "L", "train_codes": L_CODES, "review_codes": ["E-21"]})
    assert exc.value.status_code == 422


def test_unknown_cast_404(env):
    with pytest.raises(HTTPException) as exc:
        projections.queue_retrain(
            {"jaw": "L", "train_codes": [*L_CODES, "E-99"], "review_codes": []})
    assert exc.value.status_code == 404


# ------------------------------------------------ 换版复核
def test_review_accepted_switches_and_marks_old_superseded(env):
    session = env["session"]
    # 首版用全部五件训练
    projections.queue_retrain({"jaw": "L", "train_codes": L_CODES, "review_codes": []})
    projections.run_retrain({"version": "L-P01"})
    # 第二版用相同训练件 + 另选复核件 E-17：工件一致 => 逐件残差不升 => 通过
    projections.queue_retrain(
        {"jaw": "L", "train_codes": L_CODES, "review_codes": ["E-17"]})
    assert versions(session)["L-P02"]["active_at_submit"] == "L-P01"
    outcome = projections.run_retrain({"version": "L-P02"})
    assert outcome["outcome"] == "active"
    report = outcome["report"]
    assert report["accepted"] is True
    assert report["scaled_by_active_version"] is True
    item = report["items"][0]
    assert item["cast"] == "E-17" and item["increased"] is False
    assert item["baseline_residual"] == pytest.approx(item["candidate_residual"], abs=1e-9)
    assert active_of(session, "L") == "L-P02"
    assert versions(session)["L-P01"]["status"] == "superseded"
    assert versions(session)["L-P02"]["status"] == "active"


def test_review_rejected_keeps_old_version(env, monkeypatch):
    session = env["session"]
    projections.queue_retrain({"jaw": "L", "train_codes": L_CODES, "review_codes": []})
    projections.run_retrain({"version": "L-P01"})
    projections.queue_retrain(
        {"jaw": "L", "train_codes": L_CODES, "review_codes": ["E-17"]})

    real = models.fit_artifact(L_CASTS)
    degraded = {**real, "components": [[0.0] * 5, [0.0] * 5], "pca_mean": [0.0] * 5}
    monkeypatch.setattr(models, "fit_artifact", lambda rows: degraded)

    outcome = projections.run_retrain({"version": "L-P02"})
    assert outcome["outcome"] == "rejected"
    assert outcome["report"]["accepted"] is False
    assert all(item["increased"] for item in outcome["report"]["items"])
    # 旧版保留，候选版驳回且没有工件落库
    assert active_of(session, "L") == "L-P01"
    assert versions(session)["L-P02"]["status"] == "rejected"
    assert versions(session)["L-P02"]["artifact"] is None
    assert versions(session)["L-P01"]["status"] == "active"


# ------------------------------------------------ 并发取代
def test_later_submitted_that_activates_first_blocks_earlier_job(env):
    session = env["session"]
    projections.queue_retrain({"jaw": "L", "train_codes": L_CODES, "review_codes": []})
    projections.run_retrain({"version": "L-P01"})
    # 两个同向重训同时排队，都记住排队时在用版 L-P01
    projections.queue_retrain(
        {"jaw": "L", "train_codes": L_CODES, "review_codes": ["E-17"]})
    projections.queue_retrain(
        {"jaw": "L", "train_codes": L_CODES, "review_codes": ["E-17"]})
    # 后交的 L-P03 先算完并启用
    third = projections.run_retrain({"version": "L-P03"})
    assert third["outcome"] == "active"
    # 早交的 L-P02 算完时发现在用版已变，不得顶替
    second = projections.run_retrain({"version": "L-P02"})
    assert second["outcome"] == "superseded"
    assert active_of(session, "L") == "L-P03"
    assert versions(session)["L-P02"]["status"] == "superseded"
    assert versions(session)["L-P02"]["artifact"] is None


# ------------------------------------------------ 快照隔离
def test_snapshot_locks_pieces_at_queue_time(env):
    session = env["session"]
    projections.queue_retrain({"jaw": "L", "train_codes": L_CODES, "review_codes": []})
    projections.run_retrain({"version": "L-P01"})
    projections.queue_retrain(
        {"jaw": "L", "train_codes": L_CODES[:4], "review_codes": ["E-16"]})
    # 排队后补登记/改动教具：训练件 E-12 尺寸被改
    session.tables["teaching_casts"]["E-12"]["span_mm"] = 999.0
    locked = session.one(
        "SELECT * FROM projection_training_sets WHERE version_code=%s AND cast_code=%s AND role='train'",
        ("L-P02", "E-12"))
    assert locked["span_mm"] == 52
    outcome = projections.run_retrain({"version": "L-P02"})
    # 用的是快照数据，复核仍能正常给出逐件结论
    assert outcome["report"]["items"][0]["cast"] == "E-16"
    trained = session.all(
        "SELECT * FROM projection_training_sets WHERE version_code=%s AND role='train'",
        ("L-P02",))
    assert {row["cast_code"]: row["span_mm"] for row in trained}["E-12"] == 52


# ------------------------------------------------ 托槽比对绑定版本
def test_slot_fit_queues_active_version_and_rejects_stale_one(env):
    session = env["session"]
    projections.queue_retrain({"jaw": "L", "train_codes": L_CODES, "review_codes": []})
    projections.run_retrain({"version": "L-P01"})

    reply = catalogue.queue_fit("E-12", user=None)
    assert env["jobs"][-1][1] == {"cast": "E-12", "projection_version": "L-P01"}

    result = fit_module.fit_slots({"cast": "E-12", "projection_version": "L-P01"})
    assert result["projection_version"] == "L-P01"
    assert result["jaw"] == "L"
    assert {c["slot"] for c in result["candidates"]} == {"L-A1", "L-A2"}

    # 换版后，仍按旧版排队的任务必须被拒绝
    projections.queue_retrain(
        {"jaw": "L", "train_codes": L_CODES, "review_codes": ["E-17"]})
    projections.run_retrain({"version": "L-P02"})
    with pytest.raises(HTTPException) as exc:
        fit_module.fit_slots({"cast": "E-12", "projection_version": "L-P01"})
    assert exc.value.status_code == 409
    fresh = fit_module.fit_slots({"cast": "E-12", "projection_version": "L-P02"})
    assert fresh["projection_version"] == "L-P02"


def test_slot_fit_requires_existing_projection(env):
    with pytest.raises(HTTPException) as exc:
        catalogue.queue_fit("E-12", user=None)
    assert exc.value.status_code == 409


def test_slot_fit_rejects_wrong_jaw_version(env):
    projections.queue_retrain({"jaw": "R", "train_codes": R_CODES, "review_codes": []})
    projections.run_retrain({"version": "R-P01"})
    with pytest.raises(HTTPException) as exc:
        fit_module.fit_slots({"cast": "E-12", "projection_version": "R-P01"})
    assert exc.value.status_code == 422


# ------------------------------------------------ 失败与列表
def test_mark_failed_only_for_pending(env):
    session = env["session"]
    projections.queue_retrain({"jaw": "L", "train_codes": L_CODES, "review_codes": []})
    projections.mark_failed({"version": "L-P01"}, "秩不足")
    assert versions(session)["L-P01"]["status"] == "failed"
    # 失败后 worker 重试不会再启用它
    again = projections.run_retrain({"version": "L-P01"})
    assert again["outcome"] == "failed"
    assert "L" not in session.tables["jaw_states"] or active_of(session, "L") is None


def test_list_versions_reports_lines_and_reports(env):
    projections.queue_retrain({"jaw": "L", "train_codes": L_CODES, "review_codes": []})
    projections.run_retrain({"version": "L-P01"})
    data = projections.list_versions()
    assert data["active"] == {"L": "L-P01"}
    row = next(v for v in data["versions"] if v["code"] == "L-P01")
    assert row["active"] is True and row["has_artifact"] is True
    assert row["training"] == L_CODES and row["reviews"] == []
    assert row["review_report"] is None
