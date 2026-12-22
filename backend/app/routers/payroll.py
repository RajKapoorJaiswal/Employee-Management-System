import calendar
import csv
import io
from datetime import date
from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies import (
    get_current_user, get_scoped_employee_ids, has_permission, require_admin,
)
from app.models.auth import User
from app.models.organization import Employee
from app.models.payroll import (
    PaymentRecord, PayrollPeriod, PayrollRecord, Payslip, SalaryRevision, SalaryStructure,
)
from app.security import utc_now
from app.services.audit import log_audit
from app.services.payroll_calc import calculate_payroll_row, split_annual_ctc

router = APIRouter(prefix="/api/payroll", tags=["Payroll & Finance"])


class SalaryStructurePayload(BaseModel):
    employee_id: int
    effective_date: date
    annual_ctc: float
    other_allowance: float = 0.0
    other_deduction: float = 0.0
    bonus_eligible: bool = False
    bonus_type: str | None = None  # AMOUNT / PERCENTAGE
    bonus_value: float | None = None


class PayrollPeriodCreate(BaseModel):
    year: int
    month: int


class PaymentRecordPayload(BaseModel):
    payroll_record_id: int
    amount_inr: float | None = None
    reference_number: str = ""
    paid_on: date
    payment_mode: str = "BANK_TRANSFER"
    notes: str | None = None


@router.get("/salary-structures")
def list_salary_structures(user: User = Depends(require_admin), db: Session = Depends(get_db)):
    rows = db.query(SalaryStructure).filter(SalaryStructure.is_current == True).all()
    emp_map = {e.id: e for e in db.query(Employee).all()}
    return [
        {
            "id": s.id,
            "employee_id": s.employee_id,
            "employee_code": emp_map[s.employee_id].employee_id if s.employee_id in emp_map else "",
            "employee_name": emp_map[s.employee_id].full_name if s.employee_id in emp_map else "Unknown",
            "effective_date": s.effective_date.isoformat(),
            "annual_ctc": float(s.annual_ctc),
            "basic_monthly": float(s.basic_monthly),
            "hra_monthly": float(s.hra_monthly),
            "special_allowance": float(s.special_allowance),
            "other_allowance": float(s.other_allowance),
            "pf_deduction": float(s.pf_deduction),
            "professional_tax": float(s.professional_tax),
            "other_deduction": float(s.other_deduction),
        }
        for s in rows
    ]


@router.post("/salary-structures", status_code=201)
def create_salary_structure(payload: SalaryStructurePayload, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    emp = db.query(Employee).filter(Employee.id == payload.employee_id).first()
    if not emp:
        raise HTTPException(status_code=404, detail="Employee not found")
    if payload.annual_ctc <= 0:
        raise HTTPException(status_code=400, detail="Annual CTC must be positive")

    parts = split_annual_ctc(payload.annual_ctc)
    latest = (
        db.query(SalaryStructure)
        .filter(SalaryStructure.employee_id == emp.id, SalaryStructure.is_current == True)
        .order_by(SalaryStructure.effective_date.desc(), SalaryStructure.id.desc())
        .first()
    )
    if (
        latest
        and latest.effective_date == payload.effective_date
        and float(latest.annual_ctc) == float(parts["annual_ctc"])
        and float(latest.other_allowance) == float(payload.other_allowance)
        and float(latest.other_deduction) == float(payload.other_deduction)
        and bool(latest.bonus_eligible) == bool(payload.bonus_eligible)
    ):
        return {"message": "Identical salary structure already active for this effective date (no duplicate version created)", "id": latest.id, "duplicate_skipped": True}

    old_ctc = float(emp.annual_ctc or 0)
    db.query(SalaryStructure).filter(
        SalaryStructure.employee_id == emp.id, SalaryStructure.is_current == True
    ).update({"is_current": False})

    ss = SalaryStructure(
        employee_id=emp.id,
        effective_date=payload.effective_date,
        annual_ctc=parts["annual_ctc"],
        basic_monthly=parts["basic_monthly"],
        hra_monthly=parts["hra_monthly"],
        special_allowance=parts["special_allowance"],
        other_allowance=payload.other_allowance,
        pf_deduction=parts["pf_deduction"],
        professional_tax=parts["professional_tax"],
        other_deduction=payload.other_deduction,
        bonus_eligible=payload.bonus_eligible,
        bonus_type=payload.bonus_type if payload.bonus_eligible else None,
        bonus_value=payload.bonus_value if payload.bonus_eligible else None,
        is_current=True,
        created_by_id=admin.id,
    )
    db.add(ss)
    emp.annual_ctc = parts["annual_ctc"]
    emp.monthly_gross = parts["monthly_gross"]
    if old_ctc != parts["annual_ctc"]:
        db.add(SalaryRevision(
            employee_id=emp.id, previous_ctc=old_ctc, new_ctc=parts["annual_ctc"],
            effective_date=payload.effective_date, reason="Salary structure update",
            status="APPROVED", requested_by_id=admin.id, approved_by_id=admin.id,
        ))
    log_audit(db, "UPDATE_SALARY_STRUCTURE", "Employee", str(emp.id), admin.id, admin.email, f"CTC INR {parts['annual_ctc']} (eff {payload.effective_date})")
    db.commit()
    db.refresh(ss)
    return {"message": "Salary structure saved", "id": ss.id, "duplicate_skipped": False}


@router.get("/periods")
def list_payroll_periods(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    if user.role == "MANAGER" and not has_permission(db, user, "payroll.view"):
        raise HTTPException(status_code=403, detail="Permission denied: payroll.view")
    rows = db.query(PayrollPeriod).order_by(PayrollPeriod.year.desc(), PayrollPeriod.month.desc()).all()
    return [
        {
            "id": p.id, "year": p.year, "month": p.month, "label": p.label,
            "start_date": p.start_date.isoformat(), "end_date": p.end_date.isoformat(),
            "status": p.status,
            "total_gross": float(p.total_gross),
            "total_deductions": float(p.total_deductions),
            "total_net": float(p.total_net),
            "records_count": db.query(PayrollRecord).filter(PayrollRecord.period_id == p.id).count(),
            "approved_at": p.approved_at.isoformat() if p.approved_at else None,
            "is_demo": p.is_demo,
        }
        for p in rows
    ]


@router.post("/periods", status_code=201)
def create_payroll_period(payload: PayrollPeriodCreate, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    if payload.month < 1 or payload.month > 12:
        raise HTTPException(status_code=400, detail="Month must be between 1 and 12")
    if db.query(PayrollPeriod).filter(PayrollPeriod.year == payload.year, PayrollPeriod.month == payload.month).first():
        raise HTTPException(status_code=400, detail="Payroll period for this month already exists")
    last_day = calendar.monthrange(payload.year, payload.month)[1]
    label = f"{calendar.month_name[payload.month]} {payload.year}"
    period = PayrollPeriod(
        year=payload.year, month=payload.month, label=label,
        start_date=date(payload.year, payload.month, 1),
        end_date=date(payload.year, payload.month, last_day),
        status="DRAFT",
    )
    db.add(period)
    log_audit(db, "CREATE_PAYROLL_PERIOD", "PayrollPeriod", None, admin.id, admin.email, label)
    db.commit()
    db.refresh(period)
    return {"id": period.id, "label": period.label, "status": period.status}


def _evaluate_employee_for_period(db: Session, emp: Employee, period: PayrollPeriod):
    """Determine eligibility, effective salary structure, and calendar-day proration for a payroll period."""
    from decimal import Decimal, ROUND_HALF_UP
    days_in_month = calendar.monthrange(period.year, period.month)[1]

    if emp.joining_date and emp.joining_date > period.end_date:
        return None, None, 0, days_in_month, f"Joins after period ({emp.joining_date})"
    if emp.exit_date and emp.exit_date < period.start_date:
        return None, None, 0, days_in_month, f"Exited before period ({emp.exit_date})"
    if emp.employment_status in ("INACTIVE", "TERMINATED") and not emp.exit_date:
        return None, None, 0, days_in_month, f"Status {emp.employment_status}"

    ss = (
        db.query(SalaryStructure)
        .filter(
            SalaryStructure.employee_id == emp.id,
            SalaryStructure.effective_date <= period.end_date,
        )
        .order_by(SalaryStructure.effective_date.desc(), SalaryStructure.id.desc())
        .first()
    )
    if not ss:
        return None, None, 0, days_in_month, "No salary structure effective on/before period end"

    eligible_start = max(period.start_date, emp.joining_date) if emp.joining_date else period.start_date
    eligible_end = min(period.end_date, emp.exit_date) if emp.exit_date else period.end_date
    eligible_days = max(0, (eligible_end - eligible_start).days + 1)
    if eligible_days == 0:
        return None, None, 0, days_in_month, "Zero eligible days in period"

    ratio = (Decimal(eligible_days) / Decimal(days_in_month))
    def pr(val):
        return (Decimal(str(val)) * ratio).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)

    return ss, {
        "eligible_start": eligible_start,
        "eligible_end": eligible_end,
        "basic": float(pr(ss.basic_monthly)),
        "hra": float(pr(ss.hra_monthly)),
        "special": float(pr(ss.special_allowance)),
        "other_all": float(pr(ss.other_allowance)),
        "prorated": eligible_days < days_in_month,
    }, eligible_days, days_in_month, None


@router.get("/periods/{period_id}/preview-missing")
def preview_missing_payroll(period_id: int, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    """Preview which eligible employees are missing from this payroll period before generating records."""
    period = db.query(PayrollPeriod).filter(PayrollPeriod.id == period_id).first()
    if not period:
        raise HTTPException(status_code=404, detail="Payroll period not found")

    existing_emp_ids = {
        r[0] for r in db.query(PayrollRecord.employee_id).filter(PayrollRecord.period_id == period.id).all()
    }
    emps = db.query(Employee).order_by(Employee.id.asc()).all()
    missing_eligible = []
    skipped_ineligible = []
    for emp in emps:
        if emp.id in existing_emp_ids:
            continue
        ss, pdata, el_days, dim, reason = _evaluate_employee_for_period(db, emp, period)
        if not ss:
            skipped_ineligible.append({
                "employee_id": emp.employee_id, "full_name": emp.full_name,
                "employment_status": emp.employment_status, "reason": reason,
            })
            continue
        gross = round(pdata["basic"] + pdata["hra"] + pdata["special"] + pdata["other_all"], 2)
        missing_eligible.append({
            "id": emp.id, "employee_id": emp.employee_id, "full_name": emp.full_name,
            "employment_status": emp.employment_status,
            "joining_date": emp.joining_date.isoformat() if emp.joining_date else None,
            "effective_date": ss.effective_date.isoformat(),
            "annual_ctc": float(ss.annual_ctc),
            "eligible_days": el_days, "days_in_month": dim,
            "prorated": pdata["prorated"],
            "estimated_gross": gross,
        })
    return {
        "period_id": period.id,
        "label": period.label,
        "status": period.status,
        "locked": period.status in ("APPROVED", "PAID"),
        "missing_eligible": missing_eligible,
        "skipped_ineligible": skipped_ineligible,
    }


@router.post("/periods/{period_id}/calculate")
def calculate_payroll(period_id: int, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    period = db.query(PayrollPeriod).filter(PayrollPeriod.id == period_id).first()
    if not period:
        raise HTTPException(status_code=404, detail="Payroll period not found")
    if period.status in ("APPROVED", "PAID"):
        raise HTTPException(status_code=400, detail="Cannot recalculate an already approved or paid payroll period")

    existing_emp_ids = {
        r[0] for r in db.query(PayrollRecord.employee_id).filter(PayrollRecord.period_id == period.id).all()
    }
    emps = db.query(Employee).order_by(Employee.id.asc()).all()
    created = 0
    skipped_existing = 0
    skipped_ineligible = 0

    from app.models.attendance import AttendanceRecord
    for emp in emps:
        if emp.id in existing_emp_ids:
            skipped_existing += 1
            continue
        ss, pdata, el_days, days_in_month, _reason = _evaluate_employee_for_period(db, emp, period)
        if not ss:
            skipped_ineligible += 1
            continue

        # Only deduct unpaid attendance within the employee's eligible window (prevents double deduction)
        att_rows = db.query(AttendanceRecord).filter(
            AttendanceRecord.employee_id == emp.id,
            AttendanceRecord.attendance_date >= pdata["eligible_start"],
            AttendanceRecord.attendance_date <= pdata["eligible_end"],
        ).all()
        unpaid_days = sum(
            1.0 for a in att_rows if a.status in ("ABSENT", "UNPAID_LEAVE")
        ) + sum(0.5 for a in att_rows if a.status == "HALF_DAY")
        monthly_gross_base = float(ss.basic_monthly) + float(ss.hra_monthly) + float(ss.special_allowance) + float(ss.other_allowance)
        per_day = monthly_gross_base / float(days_in_month) if days_in_month else 0.0
        att_deduction = round(per_day * unpaid_days, 2)

        bonus_pay = 0.0
        if getattr(ss, "bonus_eligible", False) and getattr(ss, "bonus_value", None):
            if getattr(ss, "bonus_type", "AMOUNT") == "PERCENTAGE":
                bonus_pay = round((float(ss.annual_ctc) * float(ss.bonus_value) / 100.0) / 12.0, 2)
            else:
                bonus_pay = round(float(ss.bonus_value), 2)

        calc = calculate_payroll_row(
            pdata["basic"], pdata["hra"], pdata["special"], pdata["other_all"],
            float(ss.pf_deduction), float(ss.professional_tax),
            float(ss.other_deduction) + att_deduction,
            incentives=bonus_pay,
        )
        db.add(PayrollRecord(
            period_id=period.id, employee_id=emp.id, **calc, payment_status="PENDING",
        ))
        created += 1

    db.flush()
    all_recs = db.query(PayrollRecord).filter(PayrollRecord.period_id == period.id).all()
    total_gross = sum(float(r.gross_salary) for r in all_recs)
    total_ded = sum(float(r.total_deductions) for r in all_recs)
    total_net = sum(float(r.net_salary) for r in all_recs)

    period.total_gross = round(total_gross, 2)
    period.total_deductions = round(total_ded, 2)
    period.total_net = round(total_net, 2)
    period.status = "CALCULATED"
    log_audit(db, "CALCULATE_PAYROLL", "PayrollPeriod", str(period.id), admin.id, admin.email, f"Created {created}, skipped_existing={skipped_existing}, skipped_ineligible={skipped_ineligible}; Net INR {period.total_net}")
    db.commit()
    return {
        "message": f"Payroll calculated ({created} new record(s), {skipped_existing} existing preserved, {skipped_ineligible} ineligible skipped)",
        "created": created,
        "skipped_existing": skipped_existing,
        "skipped_ineligible": skipped_ineligible,
        "total_net": float(period.total_net),
    }


@router.post("/periods/{period_id}/approve")
def approve_payroll(period_id: int, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    period = db.query(PayrollPeriod).filter(PayrollPeriod.id == period_id).first()
    if not period:
        raise HTTPException(status_code=404, detail="Payroll period not found")
    if period.status == "APPROVED":
        raise HTTPException(status_code=400, detail="Payroll period is already approved")
    records = db.query(PayrollRecord).filter(PayrollRecord.period_id == period.id).all()
    if not records:
        raise HTTPException(status_code=400, detail="Calculate payroll before approving")

    for r in records:
        if not db.query(Payslip).filter(Payslip.payroll_record_id == r.id).first():
            num = f"RJ-PS-{period.year}{period.month:02d}-{r.employee_id:04d}"
            db.add(Payslip(payroll_record_id=r.id, payslip_number=num))

    period.status = "APPROVED"
    period.approved_by_id = admin.id
    period.approved_at = utc_now()
    log_audit(db, "APPROVE_PAYROLL", "PayrollPeriod", str(period.id), admin.id, admin.email, period.label)
    db.commit()
    return {"message": f"Payroll approved and payslips generated for {period.label}"}


@router.get("/summary")
def payroll_summary(admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    recs = db.query(PayrollRecord).all()
    total_payroll = sum(float(r.net_salary) for r in recs)
    total_paid = sum(float(r.net_salary) for r in recs if r.payment_status == "PAID")
    total_pending = sum(float(r.net_salary) for r in recs if r.payment_status == "PENDING")
    total_bonuses = sum(float(r.incentives) for r in recs)
    total_deductions = sum(float(r.total_deductions) for r in recs)
    paid_count = sum(1 for r in recs if r.payment_status == "PAID")
    unpaid_count = sum(1 for r in recs if r.payment_status != "PAID")
    return {
        "total_payroll": round(total_payroll, 2),
        "total_paid": round(total_paid, 2),
        "total_unpaid": round(max(0.0, total_payroll - total_paid), 2),
        "total_pending": round(total_pending, 2),
        "total_bonuses": round(total_bonuses, 2),
        "total_deductions": round(total_deductions, 2),
        "paid_count": paid_count,
        "unpaid_count": unpaid_count,
    }


@router.get("/periods/{period_id}/records")
def list_period_records(period_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    if user.role == "MANAGER" and not has_permission(db, user, "payroll.view"):
        raise HTTPException(status_code=403, detail="Permission denied: payroll.view")
    q = db.query(PayrollRecord).filter(PayrollRecord.period_id == period_id)
    if user.role == "MANAGER":
        scoped = get_scoped_employee_ids(db, user)
        if not scoped:
            return []
        q = q.filter(PayrollRecord.employee_id.in_(scoped))
    rows = q.all()
    emp_map = {e.id: e for e in db.query(Employee).all()}
    payslip_map = {p.payroll_record_id: p.payslip_number for p in db.query(Payslip).all()}
    pay_map = {p.payroll_record_id: p for p in db.query(PaymentRecord).all()}
    return [
        {
            "id": r.id,
            "employee_id": r.employee_id,
            "employee_code": emp_map[r.employee_id].employee_id if r.employee_id in emp_map else "",
            "employee_name": emp_map[r.employee_id].full_name if r.employee_id in emp_map else "Unknown",
            "basic": float(r.basic),
            "hra": float(r.hra),
            "allowances": float(r.allowances),
            "incentives": float(r.incentives),
            "overtime_pay": float(r.overtime_pay),
            "gross_salary": float(r.gross_salary),
            "pf_deduction": float(r.pf_deduction),
            "professional_tax": float(r.professional_tax),
            "total_deductions": float(r.total_deductions),
            "net_salary": float(r.net_salary),
            "payment_status": r.payment_status,
            "payslip_number": payslip_map.get(r.id),
            "payment_reference": pay_map[r.id].reference_number if r.id in pay_map else None,
        }
        for r in rows
    ]


@router.post("/payments")
def record_payment(payload: PaymentRecordPayload, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    from decimal import Decimal, ROUND_HALF_UP
    rec = db.query(PayrollRecord).filter(PayrollRecord.id == payload.payroll_record_id).with_for_update().first()
    if not rec:
        raise HTTPException(status_code=404, detail="Payroll record not found")

    net = Decimal(str(rec.net_salary)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    existing_payments = db.query(PaymentRecord).filter(PaymentRecord.payroll_record_id == rec.id).all()
    already_paid = sum((Decimal(str(p.amount_inr)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP) for p in existing_payments), Decimal("0.00"))
    remaining = max(Decimal("0.00"), net - already_paid)

    amt = Decimal(str(payload.amount_inr)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP) if payload.amount_inr is not None else remaining
    if amt <= Decimal("0.00"):
        raise HTTPException(status_code=400, detail="Payment amount must be greater than zero")
    if amt > remaining:
        raise HTTPException(status_code=400, detail=f"Payment amount (₹{amt}) exceeds remaining balance (₹{remaining})")

    db.add(PaymentRecord(
        payroll_record_id=rec.id,
        amount_inr=amt,
        payment_mode=payload.payment_mode.upper(),
        reference_number=(payload.reference_number or "").strip(),
        paid_on=payload.paid_on,
        notes=payload.notes,
        recorded_by_id=admin.id,
    ))
    new_paid = already_paid + amt
    new_remaining = max(Decimal("0.00"), net - new_paid)
    rec.payment_status = "PAID" if new_paid >= net else "PARTIALLY_PAID"
    log_audit(db, "RECORD_PAYMENT", "PayrollRecord", str(rec.id), admin.id, admin.email, f"₹{amt} via {payload.payment_mode} (Ref={payload.reference_number or '—'}, Status={rec.payment_status})")
    db.commit()
    return {
        "message": f"Payment of ₹{amt} recorded ({rec.payment_status})",
        "total_paid": float(new_paid),
        "remaining": float(new_remaining),
        "payment_status": rec.payment_status,
    }


@router.get("/records/{record_id}/payments")
def list_record_payments(record_id: int, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    rec = db.query(PayrollRecord).filter(PayrollRecord.id == record_id).first()
    if not rec:
        raise HTTPException(status_code=404, detail="Payroll record not found")
    rows = db.query(PaymentRecord).filter(PaymentRecord.payroll_record_id == record_id).order_by(PaymentRecord.paid_on.desc(), PaymentRecord.id.desc()).all()
    user_map = {u.id: u.full_name for u in db.query(User).all()}
    return [
        {
            "id": p.id,
            "amount_inr": float(p.amount_inr),
            "payment_date": p.paid_on.isoformat(),
            "payment_method": p.payment_mode,
            "reference_number": p.reference_number,
            "remarks": p.notes,
            "recorded_by_name": user_map.get(p.recorded_by_id, "Admin"),
            "created_at": p.created_at.isoformat() if p.created_at else None,
        }
        for p in rows
    ]


@router.get("/employee-by-code/{employee_code}")
def get_salary_employee_by_exact_code(employee_code: str, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    """Exact case-insensitive match by permanent Employee ID only (never partial match)."""
    from app.models.organization import Department
    code = employee_code.strip()
    emp = db.query(Employee).filter(Employee.employee_id == code).first()
    if not emp:
        emp = db.query(Employee).filter(Employee.employee_id.ilike(code)).first()
    if not emp or emp.employee_id.lower() != code.lower():
        raise HTTPException(status_code=404, detail=f"No employee found with exact Employee ID '{code}'")
    dept = db.query(Department).filter(Department.id == emp.department_id).first() if emp.department_id else None
    ss = db.query(SalaryStructure).filter(SalaryStructure.employee_id == emp.id, SalaryStructure.is_current == True).first()
    history = db.query(SalaryStructure).filter(SalaryStructure.employee_id == emp.id).order_by(SalaryStructure.effective_date.desc(), SalaryStructure.id.desc()).all()
    return {
        "employee": {
            "id": emp.id,
            "employee_id": emp.employee_id,
            "full_name": emp.full_name,
            "photo_url": emp.photo_url,
            "department_name": dept.name if dept else "Unassigned",
            "designation": emp.designation,
            "employment_status": emp.employment_status,
        },
        "current_structure": {
            "id": ss.id,
            "effective_date": ss.effective_date.isoformat(),
            "annual_ctc": float(ss.annual_ctc),
            "basic_monthly": float(ss.basic_monthly),
            "hra_monthly": float(ss.hra_monthly),
            "special_allowance": float(ss.special_allowance),
            "other_allowance": float(ss.other_allowance),
            "pf_deduction": float(ss.pf_deduction),
            "professional_tax": float(ss.professional_tax),
            "other_deduction": float(ss.other_deduction),
            "bonus_eligible": ss.bonus_eligible,
            "bonus_type": ss.bonus_type,
            "bonus_value": float(ss.bonus_value) if ss.bonus_value is not None else None,
        } if ss else None,
        "history": [
            {
                "id": h.id,
                "effective_date": h.effective_date.isoformat(),
                "annual_ctc": float(h.annual_ctc),
                "basic_monthly": float(h.basic_monthly),
                "hra_monthly": float(h.hra_monthly),
                "is_current": h.is_current,
                "created_at": h.created_at.isoformat() if h.created_at else None,
            }
            for h in history
        ],
    }


@router.get("/periods/{period_id}/export-csv")
def export_payroll_csv(period_id: int, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    period = db.query(PayrollPeriod).filter(PayrollPeriod.id == period_id).first()
    if not period:
        raise HTTPException(status_code=404, detail="Payroll period not found")
    records = db.query(PayrollRecord).filter(PayrollRecord.period_id == period_id).all()
    emp_map = {e.id: e for e in db.query(Employee).all()}
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(["Period", "Employee ID", "Employee Name", "Basic (INR)", "HRA", "Allowances", "Gross", "Deductions", "Net Salary (INR)", "Payment Status"])
    for r in records:
        e = emp_map.get(r.employee_id)
        writer.writerow([
            period.label, e.employee_id if e else "", e.full_name if e else "",
            float(r.basic), float(r.hra), float(r.allowances), float(r.gross_salary),
            float(r.total_deductions), float(r.net_salary), r.payment_status,
        ])
    buf.seek(0)
    return StreamingResponse(
        iter([buf.getvalue()]),
        media_type="text/csv",
        headers={"Content-Disposition": f"attachment; filename=payroll_{period.year}_{period.month:02d}.csv"},
    )


@router.get("/unified-dashboard")
def unified_payroll_dashboard(
    year: int | None = None,
    month: int | None = None,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    """Unified Admin-only Payroll overview combining regular employees + non-department workforce."""
    from decimal import Decimal
    from app.models.organization import Department
    from app.models.workforce import WorkforceCategory, WorkforceObligation, WorkforceWorker
    from app.routers.workforce import _ensure_monthly_obligations, _effective_obligation_amount, _ist_today

    today = _ist_today()
    y = year or today.year
    m = month or today.month
    _ensure_monthly_obligations(db, y, m)

    # Regular employees payroll for (y, m)
    period = db.query(PayrollPeriod).filter(PayrollPeriod.year == y, PayrollPeriod.month == m).first()
    emp_map = {e.id: e for e in db.query(Employee).all()}
    dept_map = {d.id: d.name for d in db.query(Department).all()}
    rows = []

    emp_commitment = Decimal("0.00")
    emp_paid = Decimal("0.00")
    emp_count = 0

    if period:
        recs = db.query(PayrollRecord).filter(PayrollRecord.period_id == period.id).all()
        for r in recs:
            e = emp_map.get(r.employee_id)
            net = Decimal(str(r.net_salary))
            paid_sum = sum(
                (Decimal(str(p.amount_inr)) for p in db.query(PaymentRecord).filter(PaymentRecord.payroll_record_id == r.id).all()),
                Decimal("0.00"),
            )
            if r.payment_status == "PAID" and paid_sum == 0:
                paid_sum = net
            outstanding = max(Decimal("0.00"), net - paid_sum)
            emp_commitment += net
            emp_paid += paid_sum
            emp_count += 1
            rows.append({
                "source": "EMPLOYEE",
                "record_id": r.id,
                "person_pk": r.employee_id,
                "person_id": e.employee_id if e else f"EMP-{r.employee_id}",
                "name": e.full_name if e else "Unknown",
                "category": "Regular Employee",
                "group": dept_map.get(e.department_id, "Unassigned") if e else "—",
                "net_payable": float(net),
                "amount_paid": float(paid_sum),
                "outstanding": float(outstanding),
                "due_date": period.end_date.isoformat(),
                "status": "PAID" if paid_sum >= net and net > 0 else ("PARTIALLY_PAID" if paid_sum > 0 else ("OVERDUE" if period.end_date < today else ("DUE_SOON" if (period.end_date - today).days <= 5 else "PENDING"))),
            })

    # Non-department workforce obligations for (y, m)
    obs = db.query(WorkforceObligation).filter(WorkforceObligation.year == y, WorkforceObligation.month == m).all()
    w_map = {w.id: w for w in db.query(WorkforceWorker).all()}
    cat_map = {c.id: c.name for c in db.query(WorkforceCategory).all()}
    wf_commitment = Decimal("0.00")
    wf_paid = Decimal("0.00")
    wf_count = 0

    for o in obs:
        w = w_map.get(o.worker_id)
        if not w:
            continue
        eff = _effective_obligation_amount(o)
        paid = Decimal(str(o.amount_paid))
        wf_commitment += eff
        wf_paid += paid
        wf_count += 1
        rows.append({
            "source": "WORKFORCE",
            "record_id": o.id,
            "person_pk": w.id,
            "person_id": w.worker_id,
            "name": w.full_name,
            "category": "Non-Department Workforce",
            "group": cat_map.get(w.category_id, "Other"),
            "net_payable": float(eff),
            "amount_paid": float(paid),
            "outstanding": float(max(Decimal("0.00"), eff - paid)),
            "due_date": o.due_date.isoformat(),
            "status": o.status,
        })

    total_commitment = emp_commitment + wf_commitment
    total_paid = emp_paid + wf_paid
    total_outstanding = max(Decimal("0.00"), total_commitment - total_paid)

    missing_eligible_count = 0
    if period and period.status not in ("APPROVED", "PAID"):
        existing_ids = {r[0] for r in db.query(PayrollRecord.employee_id).filter(PayrollRecord.period_id == period.id).all()}
        for e in emp_map.values():
            if e.id in existing_ids:
                continue
            ss, _pd, _ed, _dim, _rsn = _evaluate_employee_for_period(db, e, period)
            if ss:
                missing_eligible_count += 1

    return {
        "period": {
            "id": period.id if period else None,
            "status": period.status if period else "NOT_CREATED",
            "year": y, "month": m, "label": date(y, m, 1).strftime("%B %Y"),
            "missing_eligible_count": missing_eligible_count,
        },
        "stats": {
            "total_commitment": float(total_commitment),
            "employee_total": float(emp_commitment),
            "workforce_total": float(wf_commitment),
            "employees_included": emp_count,
            "workforce_included": wf_count,
            "total_paid": float(total_paid),
            "total_outstanding": float(total_outstanding),
            "paid_count": sum(1 for r in rows if r["status"] == "PAID"),
            "partial_count": sum(1 for r in rows if r["status"] == "PARTIALLY_PAID"),
            "pending_count": sum(1 for r in rows if r["status"] == "PENDING"),
            "due_soon_count": sum(1 for r in rows if r["status"] == "DUE_SOON"),
            "unpaid_count": sum(1 for r in rows if r["status"] in ("PENDING", "DUE_SOON", "OVERDUE")),
            "overdue_count": sum(1 for r in rows if r["status"] == "OVERDUE"),
        },
        "rows": rows,
    }
