import calendar
import csv
import io
import uuid
from datetime import date, datetime
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile
from fastapi.responses import FileResponse, StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy import or_
from sqlalchemy.orm import Session

from app.config import get_settings
from app.database import get_db
from app.dependencies import require_admin
from app.models.auth import User
from app.models.workforce import (
    WorkforceCategory, WorkforceObligation, WorkforcePayment,
    WorkforcePaymentTermHistory, WorkforceWorker,
)
from app.services.audit import log_audit

router = APIRouter(prefix="/api/workforce", tags=["Non-Department Workforce (Admin Only)"])

IST = ZoneInfo("Asia/Kolkata")
ALLOWED_PHOTO_EXTS = {".jpg", ".jpeg", ".png", ".webp"}


def _ist_today() -> date:
    return datetime.now(IST).date()


def _dec(val) -> Decimal:
    if val is None:
        return Decimal("0.00")
    return Decimal(str(val)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def _compute_age(dob: date | None) -> int | None:
    if not dob:
        return None
    today = _ist_today()
    return today.year - dob.year - ((today.month, today.day) < (dob.month, dob.day))


def _obligation_status(effective_due: Decimal, amount_paid: Decimal, due_date: date, today: date) -> str:
    if effective_due > Decimal("0.00") and amount_paid >= effective_due:
        return "PAID"
    if amount_paid > Decimal("0.00") and amount_paid < effective_due:
        return "PARTIALLY_PAID"
    if due_date < today:
        return "OVERDUE"
    if (due_date - today).days <= 5:
        return "DUE_SOON"
    return "PENDING"


def _effective_obligation_amount(ob: WorkforceObligation) -> Decimal:
    return _dec(ob.adjusted_amount) if ob.adjusted_amount is not None else _dec(ob.agreed_amount)


def _next_worker_id(db: Session, cat: WorkforceCategory) -> str:
    prefix = f"RAJEVO-{cat.code.strip().upper().replace(' ', '')}"
    seq = db.query(WorkforceWorker).filter(WorkforceWorker.worker_id.like(f"{prefix}-%")).count() + 1
    candidate = f"{prefix}-{seq:04d}"
    while db.query(WorkforceWorker).filter(WorkforceWorker.worker_id == candidate).first():
        seq += 1
        candidate = f"{prefix}-{seq:04d}"
    return candidate


def _next_payment_code(db: Session, year: int, month: int) -> str:
    prefix = f"WFP-{year}{month:02d}"
    seq = db.query(WorkforcePayment).filter(WorkforcePayment.payment_code.like(f"{prefix}-%")).count() + 1
    candidate = f"{prefix}-{seq:04d}"
    while db.query(WorkforcePayment).filter(WorkforcePayment.payment_code == candidate).first():
        seq += 1
        candidate = f"{prefix}-{seq:04d}"
    return candidate


def _ensure_monthly_obligations(db: Session, year: int, month: int) -> None:
    """Idempotently generate monthly obligations for active eligible workers for (year, month)."""
    today = _ist_today()
    last_day = calendar.monthrange(year, month)[1]
    period_start = date(year, month, 1)
    period_end = date(year, month, last_day)
    period_label = period_start.strftime("%B %Y")

    workers = db.query(WorkforceWorker).filter(WorkforceWorker.is_active == True).all()
    changed = False
    for w in workers:
        if w.joining_date > period_end:
            continue
        if w.payment_start_date > period_end:
            continue
        if w.exit_date and w.exit_date < period_start:
            continue
        exists = (
            db.query(WorkforceObligation)
            .filter(
                WorkforceObligation.worker_id == w.id,
                WorkforceObligation.year == year,
                WorkforceObligation.month == month,
            )
            .first()
        )
        due_day = max(1, min(w.payment_due_day or 5, last_day))
        due_date = date(year, month, due_day)
        if not exists:
            agreed = _dec(w.monthly_agreed_amount)
            status = _obligation_status(agreed, Decimal("0.00"), due_date, today)
            db.add(WorkforceObligation(
                worker_id=w.id,
                year=year,
                month=month,
                period_label=period_label,
                due_date=due_date,
                agreed_amount=agreed,
                amount_paid=Decimal("0.00"),
                status=status,
            ))
            changed = True
        else:
            eff = _effective_obligation_amount(exists)
            new_status = _obligation_status(eff, _dec(exists.amount_paid), exists.due_date, today)
            if exists.status != new_status:
                exists.status = new_status
                changed = True
    if changed:
        db.commit()


# ---------------------------------------------------------------------------
# Schemas
# ---------------------------------------------------------------------------

class CategoryPayload(BaseModel):
    code: str = Field(min_length=2, max_length=20)
    name: str = Field(min_length=2, max_length=120)
    description: str | None = None
    default_monthly_payment: Decimal | None = Field(default=None, ge=0)
    payment_frequency: str = "MONTHLY"
    is_active: bool = True


class WorkerCreatePayload(BaseModel):
    category_id: int
    full_name: str = Field(min_length=2, max_length=150)
    gender: str | None = None
    date_of_birth: date | None = None
    marital_status: str | None = None
    nationality: str | None = None
    personal_email: str | None = None
    official_email: str | None = None
    phone: str | None = None
    alt_phone: str | None = None
    emergency_contact_name: str | None = None
    emergency_contact_relationship: str | None = None
    emergency_contact_phone: str | None = None
    job_title: str = Field(min_length=2, max_length=120)
    joining_date: date
    exit_date: date | None = None
    employment_type: str = "FULL_TIME"
    work_location: str = "Bengaluru, Karnataka, India"
    work_schedule: str | None = None
    reporting_contact: str | None = None
    is_active: bool = True
    notes: str | None = None
    monthly_agreed_amount: Decimal = Field(ge=0)
    payment_frequency: str = "MONTHLY"
    payment_due_day: int = Field(default=5, ge=1, le=28)
    payment_start_date: date | None = None
    payment_method: str = "CASH"
    payment_reference_details: str | None = None


class WorkerUpdatePayload(BaseModel):
    category_id: int | None = None
    full_name: str | None = None
    gender: str | None = None
    date_of_birth: date | None = None
    marital_status: str | None = None
    nationality: str | None = None
    personal_email: str | None = None
    official_email: str | None = None
    phone: str | None = None
    alt_phone: str | None = None
    emergency_contact_name: str | None = None
    emergency_contact_relationship: str | None = None
    emergency_contact_phone: str | None = None
    job_title: str | None = None
    joining_date: date | None = None
    exit_date: date | None = None
    employment_type: str | None = None
    work_location: str | None = None
    work_schedule: str | None = None
    reporting_contact: str | None = None
    is_active: bool | None = None
    notes: str | None = None
    monthly_agreed_amount: Decimal | None = Field(default=None, ge=0)
    payment_frequency: str | None = None
    payment_due_day: int | None = Field(default=None, ge=1, le=28)
    payment_method: str | None = None
    payment_reference_details: str | None = None
    term_effective_date: date | None = None
    term_change_reason: str | None = None


class RecordPaymentPayload(BaseModel):
    amount_paid: Decimal = Field(gt=0)
    payment_date: date
    payment_method: str = "CASH"
    reference_number: str | None = None
    remarks: str | None = None


class AdjustObligationPayload(BaseModel):
    adjusted_amount: Decimal = Field(ge=0)
    adjustment_reason: str = Field(min_length=2)


class ReversePaymentPayload(BaseModel):
    reason: str = Field(min_length=2)


def _serialize_worker(w: WorkforceWorker, cat_map: dict[int, str]) -> dict:
    return {
        "id": w.id,
        "worker_id": w.worker_id,
        "category_id": w.category_id,
        "category_name": cat_map.get(w.category_id, "Unknown"),
        "full_name": w.full_name,
        "photo_url": w.photo_url,
        "gender": w.gender,
        "date_of_birth": w.date_of_birth.isoformat() if w.date_of_birth else None,
        "age": _compute_age(w.date_of_birth),
        "marital_status": w.marital_status,
        "nationality": w.nationality,
        "personal_email": w.personal_email,
        "official_email": w.official_email,
        "phone": w.phone,
        "alt_phone": w.alt_phone,
        "emergency_contact_name": w.emergency_contact_name,
        "emergency_contact_relationship": w.emergency_contact_relationship,
        "emergency_contact_phone": w.emergency_contact_phone,
        "job_title": w.job_title,
        "joining_date": w.joining_date.isoformat(),
        "exit_date": w.exit_date.isoformat() if w.exit_date else None,
        "employment_type": w.employment_type,
        "work_location": w.work_location,
        "work_schedule": w.work_schedule,
        "reporting_contact": w.reporting_contact,
        "is_active": w.is_active,
        "notes": w.notes,
        "monthly_agreed_amount": float(_dec(w.monthly_agreed_amount)),
        "payment_frequency": w.payment_frequency,
        "payment_due_day": w.payment_due_day,
        "payment_start_date": w.payment_start_date.isoformat(),
        "payment_method": w.payment_method,
        "payment_reference_details": w.payment_reference_details,
    }


# ---------------------------------------------------------------------------
# Dashboard
# ---------------------------------------------------------------------------

@router.get("/dashboard")
def workforce_dashboard(
    year: int | None = Query(default=None),
    month: int | None = Query(default=None, ge=1, le=12),
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    today = _ist_today()
    y = year or today.year
    m = month or today.month
    _ensure_monthly_obligations(db, y, m)

    workers = db.query(WorkforceWorker).all()
    total_workers = len(workers)
    active_workers = sum(1 for w in workers if w.is_active)
    inactive_workers = total_workers - active_workers

    obs = db.query(WorkforceObligation).filter(
        WorkforceObligation.year == y, WorkforceObligation.month == m
    ).all()

    commitment = sum((_effective_obligation_amount(o) for o in obs), Decimal("0.00"))
    paid_this_month = sum((_dec(o.amount_paid) for o in obs), Decimal("0.00"))
    pending_this_month = max(Decimal("0.00"), commitment - paid_this_month)
    overdue_count = sum(1 for o in obs if o.status == "OVERDUE")
    due_soon_count = sum(1 for o in obs if o.status == "DUE_SOON")

    cat_map = {c.id: c.name for c in db.query(WorkforceCategory).all()}
    worker_map = {w.id: w for w in workers}
    cat_breakdown: dict[str, dict] = {}
    for o in obs:
        w = worker_map.get(o.worker_id)
        cname = cat_map.get(w.category_id, "Other") if w else "Other"
        b = cat_breakdown.setdefault(cname, {"category": cname, "workers": 0, "due": Decimal("0.00"), "paid": Decimal("0.00")})
        b["workers"] += 1
        b["due"] += _effective_obligation_amount(o)
        b["paid"] += _dec(o.amount_paid)

    return {
        "period": {"year": y, "month": m, "label": date(y, m, 1).strftime("%B %Y")},
        "stats": {
            "total_workers": total_workers,
            "active_workers": active_workers,
            "inactive_workers": inactive_workers,
            "monthly_commitment": float(commitment),
            "paid_this_month": float(paid_this_month),
            "pending_this_month": float(pending_this_month),
            "overdue_payments": overdue_count,
            "due_soon_count": due_soon_count,
        },
        "category_summary": [
            {
                "category": v["category"],
                "workers": v["workers"],
                "due": float(v["due"]),
                "paid": float(v["paid"]),
                "pending": float(max(Decimal("0.00"), v["due"] - v["paid"])),
            }
            for v in cat_breakdown.values()
        ],
    }


# ---------------------------------------------------------------------------
# Workforce Categories
# ---------------------------------------------------------------------------

@router.get("/categories")
def list_categories(admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    cats = db.query(WorkforceCategory).order_by(WorkforceCategory.name.asc()).all()
    counts: dict[int, int] = {}
    for w in db.query(WorkforceWorker.category_id).all():
        counts[w[0]] = counts.get(w[0], 0) + 1
    return [
        {
            "id": c.id,
            "code": c.code,
            "name": c.name,
            "description": c.description,
            "default_monthly_payment": float(_dec(c.default_monthly_payment)) if c.default_monthly_payment is not None else None,
            "payment_frequency": c.payment_frequency,
            "is_active": c.is_active,
            "workers_count": counts.get(c.id, 0),
        }
        for c in cats
    ]


@router.post("/categories", status_code=201)
def create_category(payload: CategoryPayload, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    code = payload.code.strip().upper().replace(" ", "_")
    name = payload.name.strip()
    if db.query(WorkforceCategory).filter(or_(WorkforceCategory.code == code, WorkforceCategory.name == name)).first():
        raise HTTPException(status_code=400, detail="Workforce category code or name already exists")
    cat = WorkforceCategory(
        code=code, name=name, description=payload.description,
        default_monthly_payment=_dec(payload.default_monthly_payment) if payload.default_monthly_payment is not None else None,
        payment_frequency=payload.payment_frequency.upper(),
        is_active=payload.is_active,
    )
    db.add(cat)
    db.flush()
    log_audit(db, "CREATE_WORKFORCE_CATEGORY", "WorkforceCategory", str(cat.id), admin.id, admin.email, f"{cat.name} ({cat.code})")
    db.commit()
    db.refresh(cat)
    return {"id": cat.id, "code": cat.code, "name": cat.name}


@router.put("/categories/{cat_id}")
def update_category(cat_id: int, payload: CategoryPayload, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    cat = db.query(WorkforceCategory).filter(WorkforceCategory.id == cat_id).first()
    if not cat:
        raise HTTPException(status_code=404, detail="Workforce category not found")
    cat.code = payload.code.strip().upper().replace(" ", "_")
    cat.name = payload.name.strip()
    cat.description = payload.description
    cat.default_monthly_payment = _dec(payload.default_monthly_payment) if payload.default_monthly_payment is not None else None
    cat.payment_frequency = payload.payment_frequency.upper()
    cat.is_active = payload.is_active
    log_audit(db, "UPDATE_WORKFORCE_CATEGORY", "WorkforceCategory", str(cat.id), admin.id, admin.email, f"{cat.name} (active={cat.is_active})")
    db.commit()
    return {"message": "Workforce category updated"}


# ---------------------------------------------------------------------------
# Workers
# ---------------------------------------------------------------------------

@router.get("/workers")
def list_workers(
    search: str = Query(default=""),
    category_id: int | None = Query(default=None),
    is_active: bool | None = Query(default=None),
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    q = db.query(WorkforceWorker)
    if category_id is not None:
        q = q.filter(WorkforceWorker.category_id == category_id)
    if is_active is not None:
        q = q.filter(WorkforceWorker.is_active == is_active)
    if search.strip():
        like = f"%{search.strip()}%"
        q = q.filter(or_(
            WorkforceWorker.worker_id.ilike(like),
            WorkforceWorker.full_name.ilike(like),
            WorkforceWorker.job_title.ilike(like),
            WorkforceWorker.phone.ilike(like),
        ))
    rows = q.order_by(WorkforceWorker.created_at.desc()).all()
    cat_map = {c.id: c.name for c in db.query(WorkforceCategory).all()}
    return [_serialize_worker(w, cat_map) for w in rows]


@router.post("/workers", status_code=201)
def create_worker(payload: WorkerCreatePayload, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    cat = db.query(WorkforceCategory).filter(WorkforceCategory.id == payload.category_id).first()
    if not cat:
        raise HTTPException(status_code=404, detail="Workforce category not found")

    wid = _next_worker_id(db, cat)
    pstart = payload.payment_start_date or payload.joining_date
    w = WorkforceWorker(
        worker_id=wid,
        category_id=cat.id,
        full_name=payload.full_name.strip(),
        gender=payload.gender,
        date_of_birth=payload.date_of_birth,
        marital_status=payload.marital_status,
        nationality=payload.nationality,
        personal_email=payload.personal_email.strip().lower() if payload.personal_email else None,
        official_email=payload.official_email.strip().lower() if payload.official_email else None,
        phone=payload.phone,
        alt_phone=payload.alt_phone,
        emergency_contact_name=payload.emergency_contact_name,
        emergency_contact_relationship=payload.emergency_contact_relationship,
        emergency_contact_phone=payload.emergency_contact_phone,
        job_title=payload.job_title.strip(),
        joining_date=payload.joining_date,
        exit_date=payload.exit_date,
        employment_type=payload.employment_type.upper(),
        work_location=payload.work_location.strip() or "Bengaluru, Karnataka, India",
        work_schedule=payload.work_schedule,
        reporting_contact=payload.reporting_contact,
        is_active=payload.is_active,
        notes=payload.notes,
        monthly_agreed_amount=_dec(payload.monthly_agreed_amount),
        payment_frequency=payload.payment_frequency.upper(),
        payment_due_day=payload.payment_due_day,
        payment_start_date=pstart,
        payment_method=payload.payment_method.upper(),
        payment_reference_details=payload.payment_reference_details,
        created_by_id=admin.id,
    )
    db.add(w)
    db.flush()

    db.add(WorkforcePaymentTermHistory(
        worker_id=w.id,
        previous_amount=None,
        new_amount=_dec(w.monthly_agreed_amount),
        payment_frequency=w.payment_frequency,
        payment_due_day=w.payment_due_day,
        payment_method=w.payment_method,
        effective_date=pstart,
        reason="Initial payment agreement",
        changed_by_id=admin.id,
    ))
    log_audit(db, "CREATE_WORKFORCE_WORKER", "WorkforceWorker", str(w.id), admin.id, admin.email, f"Created {w.worker_id} - {w.full_name} ({cat.name})")
    db.commit()
    db.refresh(w)

    today = _ist_today()
    _ensure_monthly_obligations(db, today.year, today.month)
    return _serialize_worker(w, {cat.id: cat.name})


@router.get("/workers/{worker_pk}")
def get_worker_detail(worker_pk: int, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    w = db.query(WorkforceWorker).filter(WorkforceWorker.id == worker_pk).first()
    if not w:
        raise HTTPException(status_code=404, detail="Worker not found")
    cat_map = {c.id: c.name for c in db.query(WorkforceCategory).all()}
    obs = db.query(WorkforceObligation).filter(WorkforceObligation.worker_id == w.id).order_by(WorkforceObligation.year.desc(), WorkforceObligation.month.desc()).all()
    payments = db.query(WorkforcePayment).filter(WorkforcePayment.worker_id == w.id).order_by(WorkforcePayment.payment_date.desc(), WorkforcePayment.id.desc()).all()
    terms = db.query(WorkforcePaymentTermHistory).filter(WorkforcePaymentTermHistory.worker_id == w.id).order_by(WorkforcePaymentTermHistory.effective_date.desc(), WorkforcePaymentTermHistory.id.desc()).all()

    total_paid = sum((_dec(p.amount_paid) for p in payments), Decimal("0.00"))
    total_due = sum((_effective_obligation_amount(o) for o in obs), Decimal("0.00"))
    outstanding = max(Decimal("0.00"), total_due - total_paid)

    return {
        "worker": _serialize_worker(w, cat_map),
        "totals": {
            "total_due": float(total_due),
            "total_paid": float(total_paid),
            "outstanding": float(outstanding),
        },
        "obligations": [
            {
                "id": o.id,
                "period_label": o.period_label,
                "due_date": o.due_date.isoformat(),
                "agreed_amount": float(_dec(o.agreed_amount)),
                "adjusted_amount": float(_dec(o.adjusted_amount)) if o.adjusted_amount is not None else None,
                "effective_amount": float(_effective_obligation_amount(o)),
                "amount_paid": float(_dec(o.amount_paid)),
                "pending": float(max(Decimal("0.00"), _effective_obligation_amount(o) - _dec(o.amount_paid))),
                "status": o.status,
            }
            for o in obs
        ],
        "payments": [
            {
                "id": p.id,
                "payment_code": p.payment_code,
                "period_label": p.period_label,
                "amount_paid": float(_dec(p.amount_paid)),
                "payment_date": p.payment_date.isoformat(),
                "payment_method": p.payment_method,
                "reference_number": p.reference_number,
                "remarks": p.remarks,
                "is_reversal": p.is_reversal,
                "created_at": p.created_at.isoformat() if p.created_at else None,
            }
            for p in payments
        ],
        "terms_history": [
            {
                "id": t.id,
                "previous_amount": float(_dec(t.previous_amount)) if t.previous_amount is not None else None,
                "new_amount": float(_dec(t.new_amount)),
                "payment_frequency": t.payment_frequency,
                "payment_due_day": t.payment_due_day,
                "payment_method": t.payment_method,
                "effective_date": t.effective_date.isoformat(),
                "reason": t.reason,
            }
            for t in terms
        ],
    }


@router.put("/workers/{worker_pk}")
def update_worker(worker_pk: int, payload: WorkerUpdatePayload, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    w = db.query(WorkforceWorker).filter(WorkforceWorker.id == worker_pk).first()
    if not w:
        raise HTTPException(status_code=404, detail="Worker not found")
    updates = payload.model_dump(exclude_unset=True)
    eff_date = updates.pop("term_effective_date", None) or _ist_today()
    term_reason = updates.pop("term_change_reason", None) or "Payment terms updated by Admin"

    term_fields = {"monthly_agreed_amount", "payment_frequency", "payment_due_day", "payment_method"}
    prev_amount = _dec(w.monthly_agreed_amount)
    term_changed = any(
        f in updates and updates[f] is not None and str(updates[f]) != str(getattr(w, f))
        for f in term_fields
    )

    for k, v in updates.items():
        if k == "monthly_agreed_amount" and v is not None:
            setattr(w, k, _dec(v))
        elif k in ("employment_type", "payment_frequency", "payment_method") and isinstance(v, str):
            setattr(w, k, v.upper())
        else:
            setattr(w, k, v)

    if term_changed:
        db.add(WorkforcePaymentTermHistory(
            worker_id=w.id,
            previous_amount=prev_amount,
            new_amount=_dec(w.monthly_agreed_amount),
            payment_frequency=w.payment_frequency,
            payment_due_day=w.payment_due_day,
            payment_method=w.payment_method,
            effective_date=eff_date,
            reason=term_reason,
            changed_by_id=admin.id,
        ))

    log_audit(db, "UPDATE_WORKFORCE_WORKER", "WorkforceWorker", str(w.id), admin.id, admin.email, f"Updated {w.worker_id}: {', '.join(updates.keys())}")
    db.commit()
    db.refresh(w)
    cat_map = {c.id: c.name for c in db.query(WorkforceCategory).all()}
    return _serialize_worker(w, cat_map)


@router.post("/workers/{worker_pk}/photo")
async def upload_worker_photo(
    worker_pk: int,
    file: UploadFile = File(...),
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    w = db.query(WorkforceWorker).filter(WorkforceWorker.id == worker_pk).first()
    if not w:
        raise HTTPException(status_code=404, detail="Worker not found")
    ext = Path(file.filename or "").suffix.lower()
    if ext not in ALLOWED_PHOTO_EXTS:
        raise HTTPException(status_code=400, detail="Only JPG, JPEG, PNG, or WEBP images are allowed.")
    data = await file.read()
    if len(data) == 0 or len(data) > 5 * 1024 * 1024:
        raise HTTPException(status_code=400, detail="Photo must be between 1 byte and 5 MB.")
    photos_dir = get_settings().upload_path / "workforce_photos"
    photos_dir.mkdir(parents=True, exist_ok=True)
    fname = f"worker_{w.id}_{uuid.uuid4().hex[:10]}{ext}"
    (photos_dir / fname).write_bytes(data)
    w.photo_url = f"/api/workforce/photos/{fname}"
    log_audit(db, "UPDATE_WORKFORCE_PHOTO", "WorkforceWorker", str(w.id), admin.id, admin.email, f"Updated photo for {w.worker_id}")
    db.commit()
    return {"photo_url": w.photo_url, "message": "Worker photo updated"}


@router.get("/photos/{filename}")
def get_worker_photo(filename: str):
    safe = Path(filename).name
    path = get_settings().upload_path / "workforce_photos" / safe
    if not path.exists():
        raise HTTPException(status_code=404, detail="Photo not found")
    return FileResponse(str(path))


# ---------------------------------------------------------------------------
# Monthly Obligations & Payments
# ---------------------------------------------------------------------------

@router.get("/obligations")
def list_obligations(
    year: int | None = Query(default=None),
    month: int | None = Query(default=None, ge=1, le=12),
    category_id: int | None = Query(default=None),
    status: str | None = Query(default=None),
    search: str = Query(default=""),
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    today = _ist_today()
    y = year or today.year
    m = month or today.month
    _ensure_monthly_obligations(db, y, m)

    obs = db.query(WorkforceObligation).filter(
        WorkforceObligation.year == y, WorkforceObligation.month == m
    ).all()
    workers = {w.id: w for w in db.query(WorkforceWorker).all()}
    cats = {c.id: c.name for c in db.query(WorkforceCategory).all()}

    out = []
    term = search.strip().lower()
    for o in obs:
        w = workers.get(o.worker_id)
        if not w:
            continue
        if category_id and w.category_id != category_id:
            continue
        if status and o.status != status.upper():
            continue
        if term and term not in f"{w.worker_id} {w.full_name} {w.job_title}".lower():
            continue
        eff = _effective_obligation_amount(o)
        paid = _dec(o.amount_paid)
        out.append({
            "id": o.id,
            "worker_pk": w.id,
            "worker_id": w.worker_id,
            "worker_name": w.full_name,
            "category_id": w.category_id,
            "category_name": cats.get(w.category_id, "Other"),
            "period_label": o.period_label,
            "due_date": o.due_date.isoformat(),
            "agreed_amount": float(_dec(o.agreed_amount)),
            "adjusted_amount": float(_dec(o.adjusted_amount)) if o.adjusted_amount is not None else None,
            "adjustment_reason": o.adjustment_reason,
            "effective_amount": float(eff),
            "amount_paid": float(paid),
            "pending": float(max(Decimal("0.00"), eff - paid)),
            "status": o.status,
            "payment_method": w.payment_method,
        })
    return out


@router.put("/obligations/{obligation_id}/adjust")
def adjust_obligation(
    obligation_id: int,
    payload: AdjustObligationPayload,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    ob = db.query(WorkforceObligation).filter(WorkforceObligation.id == obligation_id).first()
    if not ob:
        raise HTTPException(status_code=404, detail="Monthly obligation not found")
    ob.adjusted_amount = _dec(payload.adjusted_amount)
    ob.adjustment_reason = payload.adjustment_reason
    eff = _effective_obligation_amount(ob)
    ob.status = _obligation_status(eff, _dec(ob.amount_paid), ob.due_date, _ist_today())
    log_audit(db, "ADJUST_WORKFORCE_OBLIGATION", "WorkforceObligation", str(ob.id), admin.id, admin.email, f"Adjusted to {eff}: {payload.adjustment_reason}")
    db.commit()
    return {"message": "Obligation adjusted", "status": ob.status, "effective_amount": float(eff)}


@router.post("/obligations/{obligation_id}/payments", status_code=201)
def record_payment(
    obligation_id: int,
    payload: RecordPaymentPayload,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    ob = db.query(WorkforceObligation).filter(WorkforceObligation.id == obligation_id).with_for_update().first()
    if not ob:
        raise HTTPException(status_code=404, detail="Monthly obligation not found")
    w = db.query(WorkforceWorker).filter(WorkforceWorker.id == ob.worker_id).first()
    cat = db.query(WorkforceCategory).filter(WorkforceCategory.id == w.category_id).first() if w else None

    amt = _dec(payload.amount_paid)
    if amt <= Decimal("0.00"):
        raise HTTPException(status_code=400, detail="Payment amount must be greater than zero")

    eff = _effective_obligation_amount(ob)
    remaining = max(Decimal("0.00"), eff - _dec(ob.amount_paid))
    if amt > remaining:
        raise HTTPException(status_code=400, detail=f"Payment amount (₹{amt}) exceeds remaining balance (₹{remaining})")

    pcode = _next_payment_code(db, ob.year, ob.month)
    p = WorkforcePayment(
        payment_code=pcode,
        obligation_id=ob.id,
        worker_id=ob.worker_id,
        worker_code_snapshot=w.worker_id if w else "",
        worker_name_snapshot=w.full_name if w else "",
        category_name_snapshot=cat.name if cat else "",
        period_label=ob.period_label,
        amount_paid=amt,
        payment_date=payload.payment_date,
        payment_method=payload.payment_method.upper(),
        reference_number=payload.reference_number,
        remarks=payload.remarks,
        is_reversal=False,
        recorded_by_id=admin.id,
    )
    db.add(p)
    ob.amount_paid = _dec(ob.amount_paid) + amt
    ob.status = _obligation_status(eff, _dec(ob.amount_paid), ob.due_date, _ist_today())

    log_audit(db, "RECORD_WORKFORCE_PAYMENT", "WorkforcePayment", pcode, admin.id, admin.email, f"{p.worker_code_snapshot} {ob.period_label}: ₹{amt} ({ob.status})")
    db.commit()
    db.refresh(p)
    return {
        "payment_code": p.payment_code,
        "obligation_status": ob.status,
        "total_paid": float(_dec(ob.amount_paid)),
        "remaining": float(max(Decimal("0.00"), eff - _dec(ob.amount_paid))),
    }


@router.post("/payments/{payment_id}/reverse", status_code=201)
def reverse_payment(
    payment_id: int,
    payload: ReversePaymentPayload,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    orig = db.query(WorkforcePayment).filter(WorkforcePayment.id == payment_id).first()
    if not orig or orig.is_reversal:
        raise HTTPException(status_code=400, detail="Payment record cannot be reversed")
    already = db.query(WorkforcePayment).filter(WorkforcePayment.reverses_payment_id == orig.id).first()
    if already:
        raise HTTPException(status_code=400, detail="This payment has already been reversed")

    ob = db.query(WorkforceObligation).filter(WorkforceObligation.id == orig.obligation_id).with_for_update().first()
    pcode = _next_payment_code(db, ob.year, ob.month)
    rev_amt = -_dec(orig.amount_paid)
    rev = WorkforcePayment(
        payment_code=pcode,
        obligation_id=ob.id,
        worker_id=orig.worker_id,
        worker_code_snapshot=orig.worker_code_snapshot,
        worker_name_snapshot=orig.worker_name_snapshot,
        category_name_snapshot=orig.category_name_snapshot,
        period_label=orig.period_label,
        amount_paid=rev_amt,
        payment_date=_ist_today(),
        payment_method=orig.payment_method,
        reference_number=orig.reference_number,
        remarks=f"REVERSAL of {orig.payment_code}: {payload.reason}",
        is_reversal=True,
        reverses_payment_id=orig.id,
        recorded_by_id=admin.id,
    )
    db.add(rev)
    ob.amount_paid = max(Decimal("0.00"), _dec(ob.amount_paid) + rev_amt)
    ob.status = _obligation_status(_effective_obligation_amount(ob), _dec(ob.amount_paid), ob.due_date, _ist_today())
    log_audit(db, "REVERSE_WORKFORCE_PAYMENT", "WorkforcePayment", pcode, admin.id, admin.email, f"Reversed {orig.payment_code}: {payload.reason}")
    db.commit()
    return {"message": f"Payment {orig.payment_code} reversed via {pcode}", "obligation_status": ob.status}


@router.get("/payments")
def list_payments(
    date_from: date | None = Query(default=None),
    date_to: date | None = Query(default=None),
    worker_id: int | None = Query(default=None),
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    q = db.query(WorkforcePayment)
    if date_from:
        q = q.filter(WorkforcePayment.payment_date >= date_from)
    if date_to:
        q = q.filter(WorkforcePayment.payment_date <= date_to)
    if worker_id:
        q = q.filter(WorkforcePayment.worker_id == worker_id)
    rows = q.order_by(WorkforcePayment.payment_date.desc(), WorkforcePayment.id.desc()).limit(300).all()
    user_map = {u.id: u.full_name for u in db.query(User).all()}
    return [
        {
            "id": p.id,
            "payment_code": p.payment_code,
            "obligation_id": p.obligation_id,
            "worker_id": p.worker_id,
            "worker_code_snapshot": p.worker_code_snapshot,
            "worker_name_snapshot": p.worker_name_snapshot,
            "category_name_snapshot": p.category_name_snapshot,
            "period_label": p.period_label,
            "amount_paid": float(_dec(p.amount_paid)),
            "payment_date": p.payment_date.isoformat(),
            "payment_method": p.payment_method,
            "reference_number": p.reference_number,
            "remarks": p.remarks,
            "is_reversal": p.is_reversal,
            "recorded_by_name": user_map.get(p.recorded_by_id, "Admin"),
            "created_at": p.created_at.isoformat() if p.created_at else None,
        }
        for p in rows
    ]


@router.get("/reports/export-csv")
def export_payments_csv(
    year: int | None = Query(default=None),
    month: int | None = Query(default=None, ge=1, le=12),
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    today = _ist_today()
    y = year or today.year
    m = month or today.month
    _ensure_monthly_obligations(db, y, m)
    obs = db.query(WorkforceObligation).filter(
        WorkforceObligation.year == y, WorkforceObligation.month == m
    ).all()
    workers = {w.id: w for w in db.query(WorkforceWorker).all()}
    cats = {c.id: c.name for c in db.query(WorkforceCategory).all()}

    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(["Period", "Worker ID", "Worker Name", "Category", "Due Date", "Agreed Amount (INR)", "Effective Amount (INR)", "Amount Paid (INR)", "Pending (INR)", "Status"])
    for o in obs:
        w = workers.get(o.worker_id)
        if not w:
            continue
        eff = _effective_obligation_amount(o)
        paid = _dec(o.amount_paid)
        writer.writerow([
            o.period_label, w.worker_id, w.full_name, cats.get(w.category_id, "Other"),
            o.due_date.isoformat(), str(_dec(o.agreed_amount)), str(eff), str(paid),
            str(max(Decimal("0.00"), eff - paid)), o.status,
        ])
    buf.seek(0)
    return StreamingResponse(
        iter([buf.getvalue()]),
        media_type="text/csv",
        headers={"Content-Disposition": f"attachment; filename=workforce_payments_{y}_{m:02d}.csv"},
    )
