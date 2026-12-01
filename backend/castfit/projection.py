from fastapi import HTTPException

from castfit import models
from castfit.stores import require
from infra.db import tx


def fit_slots(payload):
    """托槽比对：版本在排队时已绑定，按该版投影计算距离与排序。"""
    with tx() as db:
        version_code = payload["projection_version"]
        version = require(db, "projection_versions", version_code)
        if version["status"] != "active" or not version["artifact"]:
            raise HTTPException(409, f"投影版 {version_code} 已不是在用版，请重新排队比对")
        cast = require(db, "teaching_casts", payload["cast"])
        if cast["jaw"] != version["jaw"]:
            raise HTTPException(422, "复制件牙弓与所选投影版方向不一致")
        return models.analyze_stored(db, payload["cast"], version)
