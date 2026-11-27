from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from castfit.geometry import blockers
from castfit.stores import SEAL_COLUMNS, all_seals, insert, require
from infra.auth import access
from infra.db import tx

router = APIRouter(prefix="/seals")


class FillPlan(BaseModel):
    cast_code: str = Field(max_length=30)
    slot_code: str = Field(max_length=30)
    site: str = Field(min_length=2, max_length=100)


@router.get("")
def manifest(user=Depends(access())):
    with tx() as db:
        return all_seals(db)


@router.post("", status_code=201)
def fill(body: FillPlan, user=Depends(access("operator", "admin"))):
    with tx() as db:
        cast = require(db, "teaching_casts", body.cast_code, lock=True)
        slot = require(db, "foam_slots", body.slot_code, lock=True)
        existing = db.one("SELECT * FROM fill_seals WHERE cast_code=%s FOR UPDATE", (body.cast_code,))
        occupied = db.one("SELECT code FROM fill_seals WHERE slot_code=%s", (body.slot_code,))
        if existing and existing["state"] != "released":
            raise HTTPException(409, "复制件已有有效装填签")
        issues = blockers(cast, slot, occupied=bool(occupied))
        if issues:
            raise HTTPException(409, "；".join(issues))
        code = f"SEAL-{body.cast_code}"
        if existing:
            db.execute("""UPDATE fill_seals SET site=%s,slot_code=%s,state='staged',
                          updated_at=CURRENT_TIMESTAMP WHERE code=%s""",
                       (body.site, body.slot_code, code))
        else:
            insert(db, "fill_seals", SEAL_COLUMNS, {"code": code, **body.model_dump(),
                                                   "state": "staged", "previous_slot": None})
        return require(db, "fill_seals", code)


@router.post("/{code}/close")
def close(code: str, user=Depends(access("admin"))):
    with tx() as db:
        row = require(db, "fill_seals", code, lock=True)
        if row["state"] != "staged":
            raise HTTPException(409, "只有待封装填签可以封箱")
        db.execute("UPDATE fill_seals SET state='sealed',updated_at=CURRENT_TIMESTAMP WHERE code=%s", (code,))
        return require(db, "fill_seals", code)


@router.post("/{code}/unpack")
def unpack(code: str, user=Depends(access("admin"))):
    with tx() as db:
        row = require(db, "fill_seals", code, lock=True)
        if row["state"] != "sealed":
            raise HTTPException(409, "仅已封箱的装填签可以办理拆箱")
        db.execute("""UPDATE fill_seals SET previous_slot=%s,slot_code=NULL,state='released',
                      updated_at=CURRENT_TIMESTAMP WHERE code=%s""", (row["slot_code"], code))
        return require(db, "fill_seals", code)
