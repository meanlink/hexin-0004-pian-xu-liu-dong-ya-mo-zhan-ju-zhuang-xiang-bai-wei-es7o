from fastapi import APIRouter, Depends, HTTPException
from pymysql.err import IntegrityError as MysqlIntegrityError
from psycopg import IntegrityError as PgIntegrityError

from castfit.geometry import CastInput, SlotInput
from castfit.stores import CAST_COLUMNS, SLOT_COLUMNS, all_casts, all_slots, insert, require
from infra.auth import access
from infra.db import tx
from infra.queue import enqueue

router = APIRouter()


@router.get("/casts")
def list_casts(user=Depends(access())):
    with tx() as db:
        return all_casts(db)


@router.post("/casts", status_code=201)
def register_cast(body: CastInput, user=Depends(access("operator", "admin"))):
    try:
        with tx() as db:
            insert(db, "teaching_casts", CAST_COLUMNS, body.model_dump())
    except (MysqlIntegrityError, PgIntegrityError):
        raise HTTPException(409, "复制件编号已经登记") from None
    return body.model_dump()


@router.get("/slots")
def list_slots(user=Depends(access())):
    with tx() as db:
        return all_slots(db)


@router.post("/slots", status_code=201)
def register_slot(body: SlotInput, user=Depends(access("admin"))):
    try:
        with tx() as db:
            insert(db, "foam_slots", SLOT_COLUMNS, body.model_dump())
    except (MysqlIntegrityError, PgIntegrityError):
        raise HTTPException(409, "托槽编号已经登记") from None
    return body.model_dump()


@router.post("/casts/{code}/slot-fit", status_code=202)
def queue_fit(code: str, user=Depends(access("operator", "admin"))):
    with tx() as db:
        cast = require(db, "teaching_casts", code)
        state = db.one("SELECT * FROM jaw_states WHERE jaw=%s", (cast["jaw"],))
        active_version = state["active_version"] if state else None
        if not active_version:
            raise HTTPException(409, "该牙弓还没有启用的投影版，请先提交一次重训")
        version = require(db, "projection_versions", active_version)
        if version["status"] != "active":
            raise HTTPException(409, "在用投影版状态异常，请联系负责人核对版本线")
    return {"job_id": enqueue("slot-fit",
                              {"cast": code, "projection_version": active_version})}
