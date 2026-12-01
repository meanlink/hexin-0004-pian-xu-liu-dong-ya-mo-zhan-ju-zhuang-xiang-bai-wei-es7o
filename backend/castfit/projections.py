"""投影版本线：左右牙弓各一版，重训排队锁件，复核通过才换版。

规则
----
1. 首版训练成功即启用，无需复核件。
2. 换版必须带复核件；用同批复核件，按「在用版」的标准化尺度分别计算
   在用版与候选版的逐件重建残差，逐件不升（允许浮点容差）才切换，
   否则候选版驳回，保留旧版。
3. 同向重训可同时排队；任务完成时若在用版已不是排队时的版本
   （后交的先启用），早交的判为 superseded，绝不顶替当前在用版。
4. 训练件、复核件在排队时连同尺寸一起快照，之后补登记教具不影响任务。
"""
import json

import numpy as np
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from castfit import models
from castfit.geometry import FEATURES
from castfit.stores import require
from infra.auth import access
from infra.db import tx
from infra.queue import enqueue

router = APIRouter(prefix="/projections")
TRAIN_COLUMNS = ("version_code", "cast_code", "role", *FEATURES)


class RetrainIn(BaseModel):
    jaw: str = Field(pattern=r"^[LR]$")
    train_codes: list[str] = Field(default_factory=list)
    review_codes: list[str] = Field(default_factory=list)


def _is_mysql(db):
    return db.connection.__class__.__module__.startswith("pymysql")


def _ensure_jaw_state(db, jaw):
    """锁住该牙弓的版本线，返回当前在用版编码（首版为 None）。"""
    if _is_mysql(db):
        db.execute(
            "INSERT INTO jaw_states(jaw, active_version) VALUES (%s, NULL) "
            "ON DUPLICATE KEY UPDATE jaw=jaw", (jaw,))
    else:
        db.execute(
            "INSERT INTO jaw_states(jaw, active_version) VALUES (%s, NULL) "
            "ON CONFLICT (jaw) DO NOTHING", (jaw,))
    state = db.one("SELECT * FROM jaw_states WHERE jaw=%s FOR UPDATE", (jaw,))
    return state["active_version"]


def _next_version_code(db, jaw):
    row = db.one("SELECT COUNT(*) AS n FROM projection_versions WHERE jaw=%s", (jaw,))
    return f"{jaw}-P{row['n'] + 1:02d}"


def _load_casts(db, codes):
    if not codes:
        return {}
    placeholders = ",".join("%s" for _ in codes)
    rows = {row["code"]: row for row in db.all(
        f"SELECT * FROM teaching_casts WHERE code IN ({placeholders})", codes)}
    missing = [code for code in codes if code not in rows]
    if missing:
        raise HTTPException(404, "编号 %s 无记录" % "、".join(missing))
    return rows


def _snapshot(db, version_code, codes, role):
    rows = _load_casts(db, codes)
    placeholders = ", ".join("%s" for _ in TRAIN_COLUMNS)
    for code in codes:
        row = {"version_code": version_code, "cast_code": code, "role": role, **rows[code]}
        db.execute(
            f"INSERT INTO projection_training_sets ({', '.join(TRAIN_COLUMNS)}) "
            f"VALUES ({placeholders})", tuple(row[name] for name in TRAIN_COLUMNS))


def queue_retrain(payload):
    jaw = payload["jaw"]
    train_codes = list(payload.get("train_codes") or ())
    review_codes = list(payload.get("review_codes") or ())
    with tx() as db:
        active_code = _ensure_jaw_state(db, jaw)
        if not train_codes:
            train_codes = [row["code"] for row in db.all(
                "SELECT code FROM teaching_casts WHERE jaw=%s ORDER BY code", (jaw,))]
        if len(train_codes) < 4:
            raise HTTPException(422, "至少需要四件同向已测复制件训练形态投影")
        overlap = set(train_codes) & set(review_codes)
        if overlap:
            raise HTTPException(422, "复核件不能与训练件重复：%s" % "、".join(sorted(overlap)))
        all_codes = [*train_codes, *review_codes]
        cast_rows = _load_casts(db, all_codes)
        wrong_jaw = [code for code in all_codes if cast_rows[code]["jaw"] != jaw]
        if wrong_jaw:
            raise HTTPException(422, "以下复制件不属于%s牙弓：%s" % (jaw, "、".join(wrong_jaw)))
        if active_code and not review_codes:
            raise HTTPException(422, "换版重训必须另选至少一件复核件")
        code = _next_version_code(db, jaw)
        db.execute(
            "INSERT INTO projection_versions(code,jaw,status,parent_version,active_at_submit)"
            " VALUES (%s,%s,'pending',%s,%s)",
            (code, jaw, active_code, active_code))
        _snapshot(db, code, train_codes, "train")
        if review_codes:
            _snapshot(db, code, review_codes, "review")
    return {"job_id": enqueue("projection-retrain", {"version": code})}


def _set_status(db, code, status, **fields):
    assignments = ["status=%s", "updated_at=CURRENT_TIMESTAMP"]
    params = [status]
    for name, value in fields.items():
        assignments.append(f"{name}=%s")
        params.append(value)
    params.append(code)
    db.execute(f"UPDATE projection_versions SET {', '.join(assignments)} WHERE code=%s",
               tuple(params))


def _snapshot_rows(db, version_code, role):
    return db.all(
        "SELECT * FROM projection_training_sets WHERE version_code=%s AND role=%s "
        "ORDER BY cast_code", (version_code, role))


def run_retrain(payload):
    """worker 执行：拟合候选版，首版直接启用，换版走逐件残差复核。"""
    version_code = payload["version"]
    with tx() as db:
        version = require(db, "projection_versions", version_code, lock=True)
        if version["status"] != "pending":
            return {"version": version_code, "outcome": version["status"]}
        jaw = version["jaw"]
        state = db.one("SELECT * FROM jaw_states WHERE jaw=%s FOR UPDATE", (jaw,))
        current_active = state["active_version"]
        # 排队后在用版已被别的任务换掉：本任务不得顶替。
        if current_active != version["active_at_submit"]:
            _set_status(db, version_code, "superseded")
            return {"version": version_code, "outcome": "superseded",
                    "active_version": current_active}

        train_rows = _snapshot_rows(db, version_code, "train")
        artifact = models.fit_artifact(train_rows)
        review_rows = _snapshot_rows(db, version_code, "review")

        if current_active is None:
            _activate(db, jaw, version_code, artifact, report=None)
            return {"version": version_code, "outcome": "active",
                    "trained": len(train_rows), "reviewed": 0}

        active = require(db, "projection_versions", current_active, lock=True)
        active_artifact = json.loads(active["artifact"])
        report = _review(active_artifact, artifact, review_rows)
        if report["accepted"]:
            _set_status(db, current_active, "superseded")
            _activate(db, jaw, version_code, artifact, report=report)
            return {"version": version_code, "outcome": "active",
                    "trained": len(train_rows), "reviewed": len(review_rows),
                    "report": report}
        _set_status(db, version_code, "rejected",
                    review_report=json.dumps(report, ensure_ascii=False))
        return {"version": version_code, "outcome": "rejected",
                "trained": len(train_rows), "reviewed": len(review_rows),
                "report": report}


def _candidate_residuals_on_baseline_scale(baseline_artifact, candidate_artifact, review_rows):
    """候选版残差落在「在用版」尺度上：用在用版 scaler 标准化，
    再走候选版自己的主成分投影与重建。"""
    standard = models.standardize(baseline_artifact, review_rows)
    coordinates = models.transform(candidate_artifact, review_rows)
    reconstructed = models.inverse_transform(candidate_artifact, coordinates)
    return [round(float(np.sqrt(np.mean((std - rec) ** 2))), 6)
            for std, rec in zip(standard, reconstructed, strict=True)]


def _review(active_artifact, candidate_artifact, review_rows):
    """同一批复核件，统一按在用版尺度算两版逐件重建残差。"""
    baseline = models.reconstruction_rmse(active_artifact, review_rows)
    candidate = _candidate_residuals_on_baseline_scale(
        active_artifact, candidate_artifact, review_rows)
    items = []
    accepted = True
    for row, old, new in zip(review_rows, baseline, candidate, strict=True):
        increased = new > old + models.RESIDUAL_TOLERANCE
        accepted = accepted and not increased
        items.append({"cast": row["cast_code"], "baseline_residual": old,
                      "candidate_residual": new, "increased": increased})
    return {"accepted": accepted, "tolerance": models.RESIDUAL_TOLERANCE,
            "scaled_by_active_version": True, "items": items}


def _activate(db, jaw, version_code, artifact, report):
    _set_status(db, version_code, "active", artifact=json.dumps(artifact),
                review_report=json.dumps(report, ensure_ascii=False) if report else None)
    db.execute("UPDATE jaw_states SET active_version=%s WHERE jaw=%s", (version_code, jaw))


def mark_failed(payload, detail):
    with tx() as db:
        version = db.one("SELECT * FROM projection_versions WHERE code=%s FOR UPDATE",
                         (payload["version"],))
        if version and version["status"] == "pending":
            _set_status(db, version["code"], "failed", review_report=json.dumps(
                {"error": detail}, ensure_ascii=False))


def list_versions():
    with tx() as db:
        states = {row["jaw"]: row["active_version"]
                  for row in db.all("SELECT * FROM jaw_states")}
        versions = db.all(
            "SELECT code,jaw,status,parent_version,active_at_submit,created_at,updated_at,"
            "artifact,review_report FROM projection_versions ORDER BY jaw,code")
        for row in versions:
            has_artifact = row.pop("artifact") is not None
            row["has_artifact"] = has_artifact
            row["active"] = states.get(row["jaw"]) == row["code"]
            row["training"] = [item["cast_code"] for item in db.all(
                "SELECT cast_code FROM projection_training_sets "
                "WHERE version_code=%s AND role='train' ORDER BY cast_code", (row["code"],))]
            row["reviews"] = [item["cast_code"] for item in db.all(
                "SELECT cast_code FROM projection_training_sets "
                "WHERE version_code=%s AND role='review' ORDER BY cast_code", (row["code"],))]
            row["review_report"] = json.loads(row["review_report"]) if row["review_report"] else None
        return {"active": states, "versions": versions}


@router.get("")
def versions(user=Depends(access())):
    return list_versions()


@router.post("/retrain", status_code=202)
def retrain(body: RetrainIn, user=Depends(access("operator", "admin"))):
    return queue_retrain(body.model_dump())
