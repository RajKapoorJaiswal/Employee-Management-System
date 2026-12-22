from datetime import date
from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies import (
    get_current_user, get_scoped_employee_ids, has_permission, require_admin,
)
from app.models.auth import User
from app.models.leave import LeaveApplication, LeaveBalance, LeaveType
from app.models.organization import Employee
from app.security import utc_now
from app.services.audit import log_audit

router = APIRouter(prefix="/api/leave", tags=["Leave Management"])


class LeaveTypePayload(BaseModel):
    code: str
    name: str
    annual_entitlement: float = 12.0
    is_paid: bool = True
    requires_document: bool = False
    description: str | None = None


class LeaveApplyPayload(BaseModel):
    employee_id: int
    leave_type_id: int
    start_date: date
    end_date: date
    reason: str


class LeaveReviewPayload(BaseModel):
    decision: str  # APPROVED / REJECTED
    reviewer_comments: str | None = None


@router.get("/types")
def list_leave_types(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    rows = db.query(LeaveType).filter(LeaveType.is_active == True).order_by(LeaveType.name.asc()).all()
    return [
        {
            "id": t.id, "code": t.code, "name": t.name,
            "annual_entitlement": float(t.annual_entitlement),
            "is_paid": t.is_paid, "requires_document": t.requires_document,
            "description": t.description,
        }
        for t in rows
    ]


@router.post("/types", status_code=201)
def create_leave_type(payload: LeaveTypePayload, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    code = payload.code.strip().upper()
    if db.query(LeaveType).filter((LeaveType.code == code) | (LeaveType.name == payload.name.strip())).first():
        raise HTTPException(status_code=400, detail="Leave type code or name already exists")
    lt = LeaveType(
        code=code, name=payload.name.strip(), annual_entitlement=payload.annual_entitlement,
        is_paid=payload.is_paid, requires_document=payload.requires_document, description=payload.description,
    )
    db.add(lt)
    db.commit()
    db.refresh(lt)
    return {"id": lt.id, "code": lt.code, "name": lt.name}


@router.get("/balances")
def list_leave_balances(
    employee_id: int | None = Query(default=None),
    year: int | None = Query(default=None),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if user.role == "MANAGER" and not has_permission(db, user, "leave.view"):
        raise HTTPException(status_code=403, detail="Permission denied: leave.view")
    q = db.query(LeaveBalance)
    if user.role == "MANAGER":
        scoped = get_scoped_employee_ids(db, user)
        if not scoped:
            return []
        q = q.filter(LeaveBalance.employee_id.in_(scoped))
    if employee_id:
        q = q.filter(LeaveBalance.employee_id == employee_id)
    if year:
        q = q.filter(LeaveBalance.year == year)
    rows = q.limit(300).all()
    emp_map = {e.id: e.full_name for e in db.query(Employee).all()}
    lt_map = {t.id: t.name for t in db.query(LeaveType).all()}
    return [
        {
            "id": b.id,
            "employee_id": b.employee_id,
            "employee_name": emp_map.get(b.employee_id, "Unknown"),
            "leave_type_id": b.leave_type_id,
            "leave_type_name": lt_map.get(b.leave_type_id, "Unknown"),
            "year": b.year,
            "entitled_days": float(b.entitled_days),
            "used_days": float(b.used_days),
            "pending_days": float(b.pending_days),
            "available_days": float(b.entitled_days) - float(b.used_days) - float(b.pending_days),
        }
        for b in rows
    ]


@router.get("/applications")
def list_leave_applications(
    status: str | None = Query(default=None),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if user.role == "MANAGER" and not has_permission(db, user, "leave.view"):
        raise HTTPException(status_code=403, detail="Permission denied: leave.view")
    q = db.query(LeaveApplication)
    if user.role == "MANAGER":
        scoped = get_scoped_employee_ids(db, user)
        if not scoped:
            return []
        q = q.filter(LeaveApplication.employee_id.in_(scoped))
    if status:
        q = q.filter(LeaveApplication.status == status.upper())
    rows = q.order_by(LeaveApplication.created_at.desc()).limit(200).all()
    emp_map = {e.id: e for e in db.query(Employee).all()}
    lt_map = {t.id: t.name for t in db.query(LeaveType).all()}
    return [
        {
            "id": a.id,
            "employee_id": a.employee_id,
            "employee_code": emp_map[a.employee_id].employee_id if a.employee_id in emp_map else "",
            "employee_name": emp_map[a.employee_id].full_name if a.employee_id in emp_map else "Unknown",
            "leave_type_id": a.leave_type_id,
            "leave_type_name": lt_map.get(a.leave_type_id, "Unknown"),
            "start_date": a.start_date.isoformat(),
            "end_date": a.end_date.isoformat(),
            "days_count": float(a.days_count),
            "reason": a.reason,
            "status": a.status,
            "reviewer_comments": a.reviewer_comments,
            "created_at": a.created_at.isoformat() if a.created_at else None,
            "is_demo": a.is_demo,
        }
        for a in rows
    ]


@router.post("/applications", status_code=201)
def apply_leave(payload: LeaveApplyPayload, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    if user.role == "MANAGER" and payload.employee_id not in get_scoped_employee_ids(db, user):
        raise HTTPException(status_code=403, detail="Employee is outside your scope")
    if payload.end_date < payload.start_date:
        raise HTTPException(status_code=400, detail="End date cannot be before start date")

    lt = db.query(LeaveType).filter(LeaveType.id == payload.leave_type_id).first()
    if not lt:
        raise HTTPException(status_code=404, detail="Leave type not found")

    overlap = db.query(LeaveApplication).filter(
        LeaveApplication.employee_id == payload.employee_id,
        LeaveApplication.status.in_(["PENDING", "APPROVED"]),
        LeaveApplication.start_date <= payload.end_date,
        LeaveApplication.end_date >= payload.start_date,
    ).first()
    if overlap:
        raise HTTPException(status_code=400, detail="Overlapping leave application already exists for these dates")

    days_count = float((payload.end_date - payload.start_date).days + 1)
    year = payload.start_date.year
    bal = db.query(LeaveBalance).filter(
        LeaveBalance.employee_id == payload.employee_id,
        LeaveBalance.leave_type_id == lt.id,
        LeaveBalance.year == year,
    ).first()
    if not bal:
        bal = LeaveBalance(
            employee_id=payload.employee_id, leave_type_id=lt.id, year=year,
            entitled_days=float(lt.annual_entitlement), used_days=0.0, pending_days=0.0,
        )
        db.add(bal)
        db.flush()

    available = float(bal.entitled_days) - float(bal.used_days) - float(bal.pending_days)
    if lt.is_paid and days_count > available:
        raise HTTPException(status_code=400, detail=f"Insufficient leave balance (available: {available} days)")

    app_rec = LeaveApplication(
        employee_id=payload.employee_id,
        leave_type_id=lt.id,
        start_date=payload.start_date,
        end_date=payload.end_date,
        days_count=days_count,
        reason=payload.reason.strip(),
        status="PENDING",
        applied_by_id=user.id,
    )
    bal.pending_days = float(bal.pending_days) + days_count
    db.add(app_rec)
    log_audit(db, "APPLY_LEAVE", "LeaveApplication", str(payload.employee_id), user.id, user.email, f"{days_count}d {lt.code}")
    db.commit()
    db.refresh(app_rec)
    return {"id": app_rec.id, "days_count": days_count, "status": app_rec.status}


@router.post("/applications/{app_id}/review")
def review_leave(
    app_id: int,
    payload: LeaveReviewPayload,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if user.role == "MANAGER" and not has_permission(db, user, "leave.approve"):
        raise HTTPException(status_code=403, detail="Permission denied: leave.approve")

    app_rec = db.query(LeaveApplication).filter(LeaveApplication.id == app_id).first()
    if not app_rec:
        raise HTTPException(status_code=404, detail="Leave application not found")
    if user.role == "MANAGER" and app_rec.employee_id not in get_scoped_employee_ids(db, user):
        raise HTTPException(status_code=403, detail="Employee is outside your authorized scope")
    if app_rec.status != "PENDING":
        raise HTTPException(status_code=400, detail="Only pending leave applications can be reviewed")

    decision = payload.decision.upper()
    if decision not in ("APPROVED", "REJECTED"):
        raise HTTPException(status_code=400, detail="Decision must be APPROVED or REJECTED")

    bal = db.query(LeaveBalance).filter(
        LeaveBalance.employee_id == app_rec.employee_id,
        LeaveBalance.leave_type_id == app_rec.leave_type_id,
        LeaveBalance.year == app_rec.start_date.year,
    ).first()
    if bal:
        bal.pending_days = max(0.0, float(bal.pending_days) - float(app_rec.days_count))
        if decision == "APPROVED":
            bal.used_days = float(bal.used_days) + float(app_rec.days_count)

    app_rec.status = decision
    app_rec.reviewed_by_id = user.id
    app_rec.reviewer_comments = payload.reviewer_comments
    app_rec.reviewed_at = utc_now()
    log_audit(db, "REVIEW_LEAVE", "LeaveApplication", str(app_rec.id), user.id, user.email, decision)
    db.commit()
    return {"message": f"Leave application {decision.lower()}"}
