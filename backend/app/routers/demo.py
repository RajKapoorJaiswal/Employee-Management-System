from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies import require_admin
from app.models.auth import User
from app.services.demo_seed import get_demo_status, reset_demo_data, seed_demo_data

router = APIRouter(prefix="/api/demo", tags=["Demo Data Management"])


class ResetConfirmPayload(BaseModel):
    confirm_text: str


@router.get("/status")
def demo_status(admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    return get_demo_status(db)


@router.post("/seed")
def trigger_seed(admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    return seed_demo_data(db, actor=admin)


@router.post("/reset")
def trigger_reset(payload: ResetConfirmPayload, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    if payload.confirm_text.strip().upper() != "RESET DEMO":
        raise HTTPException(status_code=400, detail="Type 'RESET DEMO' to confirm resetting demo records only.")
    return reset_demo_data(db, actor=admin)


@router.post("/recreate")
def trigger_recreate(payload: ResetConfirmPayload, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    if payload.confirm_text.strip().upper() != "RESET DEMO":
        raise HTTPException(status_code=400, detail="Type 'RESET DEMO' to confirm recreating demo records.")
    reset_demo_data(db, actor=admin)
    return seed_demo_data(db, actor=admin)
