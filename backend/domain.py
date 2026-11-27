from fastapi import APIRouter

from castfit.catalogue import router as catalogue
from castfit.demo import seed
from castfit.projection import fit_slots
from castfit.seals import router as seals

router = APIRouter()
router.include_router(catalogue)
router.include_router(seals)
JOBS = {"slot-fit": fit_slots}
