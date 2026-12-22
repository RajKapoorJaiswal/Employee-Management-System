import csv
import io
import uuid
from datetime import date
from pathlib import Path
from typing import Optional
from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile
from fastapi.responses import FileResponse, StreamingResponse
from pydantic import BaseModel, EmailStr
from sqlalchemy import asc, desc, or_
from sqlalchemy.orm import Session

from app.config import get_settings
from app.database import get_db
from app.dependencies import (
    ensure_employee_in_scope, get_current_user, get_scoped_employee_ids,
    has_permission, require_admin,
)
from app.models.attendance import AttendanceRecord
from app.models.auth import User
from app.models.lifecycle import AuditLog, Document, EmployeeIncident
from app.models.operations import PerformanceReview, Task
from app.models.organization import Department, Employee, EmployeeCategory, EmployeeIdSequence, Team, TeamMembership
from app.models.payroll import SalaryRevision, SalaryStructure
from app.security import hash_password, utc_now
from app.services.audit import log_audit
from app.services.payroll_calc import split_annual_ctc

router = APIRouter(prefix="/api/employees", tags=["Employees"])


def _next_employee_id(db: Session, category_id: int | None = None, department_id: int | None = None) -> str:
    """Concurrency-safe database-backed Employee ID generator: RAJEVO-<PREFIX>-0001."""
    prefix = "GENERAL"
    if category_id:
        cat = db.query(EmployeeCategory).filter(EmployeeCategory.id == category_id).first()
        if cat and cat.id_prefix:
            prefix = cat.id_prefix.strip().upper().replace(" ", "").replace("-", "")
    elif department_id:
        dept = db.query(Department).filter(Department.id == department_id).first()
        if dept and dept.code:
            prefix = dept.code.strip().upper().replace(" ", "").replace("-", "")

    seq_row = db.query(EmployeeIdSequence).filter(EmployeeIdSequence.prefix == prefix).with_for_update().first()
    if not seq_row:
        seq_row = EmployeeIdSequence(prefix=prefix, last_number=0)
        db.add(seq_row)
        db.flush()

    next_num = seq_row.last_number + 1
    candidate = f"RAJEVO-{prefix}-{next_num:04d}"
    while db.query(Employee).filter(Employee.employee_id == candidate).first():
        next_num += 1
        candidate = f"RAJEVO-{prefix}-{next_num:04d}"

    seq_row.last_number = next_num
    db.flush()
    return candidate


def _serialize_employee(
    emp: Employee,
    dept_map: dict,
    team_map: dict,
    user_map: dict,
    include_salary: bool = True,
) -> dict:
    data = {
        "id": emp.id,
        "employee_id": emp.employee_id,
        "full_name": emp.full_name,
        "photo_url": emp.photo_url,
        "photo_updated_by_id": emp.photo_updated_by_id,
        "photo_updated_at": emp.photo_updated_at.isoformat() if emp.photo_updated_at else None,
        "date_of_birth": emp.date_of_birth.isoformat() if emp.date_of_birth else None,
        "gender": emp.gender,
        "marital_status": emp.marital_status,
        "nationality": emp.nationality,
        "personal_email": emp.personal_email,
        "company_email": emp.company_email,
        "phone": emp.phone,
        "alt_phone": emp.alt_phone,
        "emergency_contact_name": emp.emergency_contact_name,
        "emergency_contact_phone": emp.emergency_contact_phone,
        "address": emp.address,
        "joining_date": emp.joining_date.isoformat() if emp.joining_date else None,
        "designation": emp.designation,
        "specialization": emp.specialization,
        "employment_type": emp.employment_type,
        "department_id": emp.department_id,
        "department_name": dept_map.get(emp.department_id),
        "category_id": emp.category_id,
        "team_id": emp.team_id,
        "team_name": team_map.get(emp.team_id),
        "reporting_manager_id": emp.reporting_manager_id,
        "reporting_manager_name": user_map.get(emp.reporting_manager_id),
        "team_leader_user_id": emp.team_leader_user_id,
        "team_leader_name": user_map.get(emp.team_leader_user_id),
        "employment_status": emp.employment_status,
        "work_location": emp.work_location,
        "probation_status": emp.probation_status,
        "confirmation_date": emp.confirmation_date.isoformat() if emp.confirmation_date else None,
        "resignation_date": emp.resignation_date.isoformat() if emp.resignation_date else None,
        "exit_date": emp.exit_date.isoformat() if emp.exit_date else None,
        "skills": emp.skills,
        "education": emp.education,
        "qualifications": emp.qualifications,
        "previous_experience": emp.previous_experience,
        "certifications": emp.certifications,
        "bio": emp.bio,
        "has_kiosk_pin": bool(emp.kiosk_pin_hash),
        "is_active": emp.is_active,
        "is_demo": emp.is_demo,
        "created_at": emp.created_at.isoformat() if emp.created_at else None,
    }
    if include_salary:
        data["annual_ctc"] = float(emp.annual_ctc) if emp.annual_ctc is not None else None
        data["monthly_gross"] = float(emp.monthly_gross) if emp.monthly_gross is not None else None
    else:
        data["annual_ctc"] = None
        data["monthly_gross"] = None
    return data


def _attach_admin_sensitive(data: dict, emp: Employee) -> dict:
    data["permanent_address"] = emp.permanent_address
    data["bank_name"] = emp.bank_name
    data["account_holder_name"] = emp.account_holder_name
    data["account_number"] = emp.account_number
    data["ifsc_code"] = emp.ifsc_code
    data["pan_number"] = emp.pan_number
    data["uan_number"] = emp.uan_number
    return data


class EmployeeCreate(BaseModel):
    full_name: str
    company_email: EmailStr
    personal_email: EmailStr | None = None
    phone: str | None = None
    date_of_birth: date | None = None
    gender: str | None = None
    emergency_contact_name: str | None = None
    emergency_contact_phone: str | None = None
    address: str | None = None
    joining_date: date
    designation: str
    specialization: str | None = None
    employment_type: str = "FULL_TIME"
    department_id: int | None = None
    category_id: int | None = None
    team_id: int | None = None
    reporting_manager_id: int | None = None
    team_leader_user_id: int | None = None
    employment_status: str = "ACTIVE"
    probation_status: str = "PROBATION"
    permanent_address: str | None = None
    bank_name: str | None = None
    account_holder_name: str | None = None
    account_number: str | None = None
    ifsc_code: str | None = None
    pan_number: str | None = None
    uan_number: str | None = None
    skills: str | None = None
    education: str | None = None
    previous_experience: str | None = None
    certifications: str | None = None
    annual_ctc: float | None = None
    kiosk_pin: str | None = None


class EmployeeUpdate(BaseModel):
    """Note: employee_id is intentionally excluded — Employee IDs are permanent and immutable."""
    full_name: str | None = None
    personal_email: str | None = None
    phone: str | None = None
    alt_phone: str | None = None
    date_of_birth: date | None = None
    gender: str | None = None
    marital_status: str | None = None
    nationality: str | None = None
    emergency_contact_name: str | None = None
    emergency_contact_phone: str | None = None
    address: str | None = None
    permanent_address: str | None = None
    designation: str | None = None
    specialization: str | None = None
    employment_type: str | None = None
    department_id: int | None = None
    category_id: int | None = None
    team_id: int | None = None
    reporting_manager_id: int | None = None
    team_leader_user_id: int | None = None
    employment_status: str | None = None
    probation_status: str | None = None
    confirmation_date: date | None = None
    resignation_date: date | None = None
    exit_date: date | None = None
    skills: str | None = None
    education: str | None = None
    qualifications: str | None = None
    previous_experience: str | None = None
    certifications: str | None = None
    bio: str | None = None
    annual_ctc: float | None = None
    bank_name: str | None = None
    account_holder_name: str | None = None
    account_number: str | None = None
    ifsc_code: str | None = None
    pan_number: str | None = None
    uan_number: str | None = None
    is_active: bool | None = None
    kiosk_pin: str | None = None


class KioskPinRequest(BaseModel):
    pin: str


@router.get("/assignment-options")
def get_assignment_options(admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    """Dynamic Manager -> Teams options from MySQL for the Admin Employee Assignment form."""
    depts = db.query(Department).order_by(Department.name.asc()).all()
    dept_map = {d.id: d.name for d in depts}
    teams = db.query(Team).order_by(Team.name.asc()).all()
    managers = db.query(User).filter(User.role == "MANAGER", User.is_active == True).order_by(User.full_name.asc()).all()

    mgr_cards = []
    for m in managers:
        prof = m.manager_profile
        managed_teams = [
            {
                "id": t.id,
                "code": t.code,
                "name": t.name,
                "department_id": t.department_id,
                "department_name": dept_map.get(t.department_id, ""),
                "members_count": db.query(Employee).filter(Employee.team_id == t.id, Employee.is_active == True).count(),
            }
            for t in teams
            if t.manager_user_id == m.id or t.team_leader_user_id == m.id
        ]
        mgr_cards.append({
            "id": m.id,
            "full_name": m.full_name,
            "email": m.email,
            "avatar_url": m.avatar_url,
            "designation": m.designation or "Manager",
            "department_id": prof.department_id if prof else None,
            "department_name": dept_map.get(prof.department_id) if prof and prof.department_id else "Unassigned",
            "teams_count": len(managed_teams),
            "teams": managed_teams,
        })

    return {
        "departments": [{"id": d.id, "code": d.code, "name": d.name} for d in depts],
        "managers": mgr_cards,
        "specializations": [
            "DevOps Engineer", "Java Developer", "Python Developer", "Software Tester",
            "QA Engineer", "Frontend Developer", "Backend Developer", "Cloud Engineer",
            "Full Stack Developer",
        ],
    }


@router.get("")
def list_employees(
    search: Optional[str] = Query(default=None),
    department_id: Optional[int] = Query(default=None),
    team_id: Optional[int] = Query(default=None),
    status: Optional[str] = Query(default=None),
    is_active: Optional[bool] = Query(default=None),
    sort_by: str = Query(default="created_at"),
    sort_dir: str = Query(default="desc"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=200),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if user.role == "MANAGER" and not has_permission(db, user, "employees.view"):
        raise HTTPException(status_code=403, detail="Permission denied: employees.view")

    q = db.query(Employee)
    if user.role == "MANAGER":
        scoped = get_scoped_employee_ids(db, user)
        if not scoped:
            return {"items": [], "total": 0, "page": page, "page_size": page_size}
        q = q.filter(Employee.id.in_(scoped))

    if search:
        s = f"%{search.strip()}%"
        q = q.filter(
            or_(
                Employee.full_name.ilike(s),
                Employee.employee_id.ilike(s),
                Employee.company_email.ilike(s),
                Employee.designation.ilike(s),
            )
        )
    if department_id is not None:
        q = q.filter(Employee.department_id == department_id)
    if team_id is not None:
        q = q.filter(Employee.team_id == team_id)
    if status:
        q = q.filter(Employee.employment_status == status.upper())
    if is_active is not None:
        q = q.filter(Employee.is_active == is_active)

    sort_col = {
        "full_name": Employee.full_name,
        "employee_id": Employee.employee_id,
        "joining_date": Employee.joining_date,
        "designation": Employee.designation,
        "created_at": Employee.created_at,
    }.get(sort_by, Employee.created_at)
    q = q.order_by(asc(sort_col) if sort_dir == "asc" else desc(sort_col))

    total = q.count()
    items = q.offset((page - 1) * page_size).limit(page_size).all()

    dept_map = {d.id: d.name for d in db.query(Department).all()}
    team_map = {t.id: t.name for t in db.query(Team).all()}
    user_map = {u.id: u.full_name for u in db.query(User).all()}
    include_salary = user.role == "ADMIN" or has_permission(db, user, "salary.view")

    return {
        "items": [_serialize_employee(e, dept_map, team_map, user_map, include_salary) for e in items],
        "total": total,
        "page": page,
        "page_size": page_size,
    }


@router.post("", status_code=201)
def create_employee(
    payload: EmployeeCreate,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    if db.query(Employee).filter(Employee.company_email == payload.company_email.lower()).first():
        raise HTTPException(status_code=400, detail="An employee with this company email already exists")

    emp_code = _next_employee_id(db, category_id=payload.category_id, department_id=payload.department_id)
    monthly_gross = round(payload.annual_ctc / 12.0, 2) if payload.annual_ctc else None
    emp = Employee(
        employee_id=emp_code,
        full_name=payload.full_name.strip(),
        company_email=payload.company_email.lower(),
        personal_email=payload.personal_email.lower() if payload.personal_email else None,
        phone=payload.phone,
        date_of_birth=payload.date_of_birth,
        gender=payload.gender,
        emergency_contact_name=payload.emergency_contact_name,
        emergency_contact_phone=payload.emergency_contact_phone,
        address=payload.address,
        joining_date=payload.joining_date,
        designation=payload.designation.strip(),
        specialization=payload.specialization.strip() if payload.specialization else None,
        employment_type=payload.employment_type,
        department_id=payload.department_id,
        category_id=payload.category_id,
        team_id=payload.team_id,
        reporting_manager_id=payload.reporting_manager_id,
        team_leader_user_id=payload.team_leader_user_id,
        employment_status=payload.employment_status,
        probation_status=payload.probation_status,
        permanent_address=payload.permanent_address,
        bank_name=payload.bank_name,
        account_holder_name=payload.account_holder_name,
        account_number=payload.account_number,
        ifsc_code=payload.ifsc_code,
        pan_number=payload.pan_number,
        uan_number=payload.uan_number,
        skills=payload.skills,
        education=payload.education,
        previous_experience=payload.previous_experience,
        certifications=payload.certifications,
        annual_ctc=payload.annual_ctc,
        monthly_gross=monthly_gross,
        kiosk_pin_hash=hash_password(payload.kiosk_pin) if payload.kiosk_pin else None,
        work_location="Bengaluru, Karnataka, India",
    )
    db.add(emp)
    db.flush()

    if payload.annual_ctc and payload.annual_ctc > 0:
        parts = split_annual_ctc(payload.annual_ctc)
        db.add(SalaryStructure(
            employee_id=emp.id,
            effective_date=payload.joining_date,
            annual_ctc=parts["annual_ctc"],
            basic_monthly=parts["basic_monthly"],
            hra_monthly=parts["hra_monthly"],
            special_allowance=parts["special_allowance"],
            other_allowance=parts["other_allowance"],
            pf_deduction=parts["pf_deduction"],
            professional_tax=parts["professional_tax"],
            other_deduction=0.0,
            is_current=True,
            created_by_id=admin.id,
        ))

    log_audit(db, "CREATE_EMPLOYEE", "Employee", str(emp.id), admin.id, admin.email, f"Created {emp.employee_id} - {emp.full_name}")
    db.commit()
    db.refresh(emp)

    dept_map = {d.id: d.name for d in db.query(Department).all()}
    team_map = {t.id: t.name for t in db.query(Team).all()}
    user_map = {u.id: u.full_name for u in db.query(User).all()}
    return _serialize_employee(emp, dept_map, team_map, user_map, True)


@router.get("/export/csv")
def export_employees_csv(admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    employees = db.query(Employee).order_by(Employee.employee_id.asc()).all()
    dept_map = {d.id: d.name for d in db.query(Department).all()}
    team_map = {t.id: t.name for t in db.query(Team).all()}
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(["Employee ID", "Full Name", "Company Email", "Phone", "Designation", "Department", "Team", "Joining Date", "Status", "Annual CTC (INR)"])
    for e in employees:
        writer.writerow([
            e.employee_id, e.full_name, e.company_email, e.phone or "", e.designation,
            dept_map.get(e.department_id, ""), team_map.get(e.team_id, ""),
            e.joining_date.isoformat() if e.joining_date else "",
            e.employment_status, float(e.annual_ctc) if e.annual_ctc else "",
        ])
    buf.seek(0)
    return StreamingResponse(
        iter([buf.getvalue()]),
        media_type="text/csv",
        headers={"Content-Disposition": "attachment; filename=rajevo_employees.csv"},
    )


@router.post("/import/csv")
async def import_employees_csv(
    file: UploadFile = File(...),
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    if not file.filename or not file.filename.lower().endswith(".csv"):
        raise HTTPException(status_code=400, detail="Only CSV files are supported")
    raw = (await file.read()).decode("utf-8-sig", errors="replace")
    reader = csv.DictReader(io.StringIO(raw))
    created = 0
    skipped = 0
    for row in reader:
        email = (row.get("company_email") or row.get("email") or "").strip().lower()
        name = (row.get("full_name") or row.get("name") or "").strip()
        desig = (row.get("designation") or "Software Engineer").strip()
        if not email or not name:
            skipped += 1
            continue
        if db.query(Employee).filter(Employee.company_email == email).first():
            skipped += 1
            continue
        db.add(Employee(
            employee_id=_next_employee_id(db),
            full_name=name,
            company_email=email,
            phone=(row.get("phone") or "").strip() or None,
            designation=desig,
            joining_date=date.today(),
            employment_status="ACTIVE",
            work_location="Bengaluru, Karnataka, India",
        ))
        db.flush()
        created += 1
    log_audit(db, "IMPORT_EMPLOYEES_CSV", "Employee", None, admin.id, admin.email, f"Created={created}, Skipped={skipped}")
    db.commit()
    return {"created": created, "skipped": skipped}


@router.get("/{employee_pk}")
def get_employee_detail(
    employee_pk: int,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if user.role == "MANAGER" and not has_permission(db, user, "employees.view"):
        raise HTTPException(status_code=403, detail="Permission denied: employees.view")
    emp = ensure_employee_in_scope(db, user, employee_pk)
    dept_map = {d.id: d.name for d in db.query(Department).all()}
    team_map = {t.id: t.name for t in db.query(Team).all()}
    user_map = {u.id: u.full_name for u in db.query(User).all()}
    include_salary = user.role == "ADMIN" or has_permission(db, user, "salary.view")
    include_docs = user.role == "ADMIN" or has_permission(db, user, "employees.documents")

    profile = _serialize_employee(emp, dept_map, team_map, user_map, include_salary)
    if user.role == "ADMIN":
        profile = _attach_admin_sensitive(profile, emp)

    tasks = db.query(Task).filter(Task.assigned_employee_id == emp.id).order_by(Task.created_at.desc()).limit(20).all()
    reviews = db.query(PerformanceReview).filter(PerformanceReview.employee_id == emp.id).order_by(PerformanceReview.created_at.desc()).all()

    docs = []
    if include_docs:
        doc_rows = db.query(Document).filter(Document.employee_id == emp.id).order_by(Document.created_at.desc()).all()
        docs = [
            {
                "id": d.id,
                "category": d.category,
                "original_filename": d.original_filename,
                "size_bytes": d.size_bytes,
                "created_at": d.created_at.isoformat() if d.created_at else None,
            }
            for d in doc_rows
        ]

    salary_history = []
    if include_salary:
        revs = db.query(SalaryRevision).filter(SalaryRevision.employee_id == emp.id).order_by(SalaryRevision.effective_date.desc()).all()
        salary_history = [
            {
                "id": r.id,
                "previous_ctc": float(r.previous_ctc),
                "new_ctc": float(r.new_ctc),
                "effective_date": r.effective_date.isoformat(),
                "reason": r.reason,
                "status": r.status,
            }
            for r in revs
        ]

    team_hist_rows = (
        db.query(TeamMembership)
        .filter(TeamMembership.employee_id == emp.id)
        .order_by(TeamMembership.is_active.desc(), TeamMembership.id.desc())
        .all()
    )
    att_rows = (
        db.query(AttendanceRecord)
        .filter(AttendanceRecord.employee_id == emp.id)
        .order_by(AttendanceRecord.attendance_date.desc())
        .limit(15)
        .all()
    )
    audit_history = []
    incidents = []
    if user.role == "ADMIN":
        a_rows = (
            db.query(AuditLog)
            .filter(AuditLog.entity_type == "Employee", AuditLog.entity_id == str(emp.id))
            .order_by(AuditLog.created_at.desc())
            .limit(20)
            .all()
        )
        audit_history = [
            {
                "id": a.id,
                "action": a.action,
                "actor_email": a.actor_email,
                "details": a.details,
                "created_at": a.created_at.isoformat() if a.created_at else None,
            }
            for a in a_rows
        ]
        inc_rows = (
            db.query(EmployeeIncident)
            .filter(EmployeeIncident.employee_id == emp.id)
            .order_by(EmployeeIncident.created_at.desc())
            .all()
        )
        incidents = [
            {
                "id": i.id,
                "reference_number": i.reference_number,
                "incident_date": i.incident_date.isoformat(),
                "category": i.category,
                "investigation_status": i.investigation_status,
                "description": i.description,
            }
            for i in inc_rows
        ]

    return {
        "employee": profile,
        "tasks": [
            {"id": t.id, "title": t.title, "status": t.status, "priority": t.priority, "deadline": t.deadline.isoformat() if t.deadline else None, "progress": t.progress}
            for t in tasks
        ],
        "performance_reviews": [
            {"id": r.id, "review_period": r.review_period, "goals": r.goals, "achievements": r.achievements, "manager_feedback": r.manager_feedback, "rating": r.rating, "status": r.status}
            for r in reviews
        ],
        "documents": docs,
        "salary_history": salary_history,
        "team_history": [
            {
                "id": tm.id,
                "team_name": team_map.get(tm.team_id, f"Team #{tm.team_id}"),
                "role_in_team": tm.role_in_team,
                "joined_at": tm.joined_at.isoformat() if tm.joined_at else None,
                "left_at": tm.left_at.isoformat() if tm.left_at else None,
                "previous_manager_name": user_map.get(tm.previous_manager_id),
                "new_manager_name": user_map.get(tm.new_manager_id),
                "is_active": tm.is_active,
            }
            for tm in team_hist_rows
        ],
        "attendance_recent": [
            {
                "id": a.id,
                "attendance_date": a.attendance_date.isoformat(),
                "status": a.status,
                "source": a.source,
                "notes": a.notes,
            }
            for a in att_rows
        ],
        "incidents": incidents,
        "audit_history": audit_history,
        "permissions": {
            "can_view_salary": include_salary,
            "can_view_documents": include_docs,
            "can_edit": user.role == "ADMIN" or has_permission(db, user, "employees.edit") or has_permission(db, user, "employees.edit_personal") or has_permission(db, user, "employees.edit_contact") or has_permission(db, user, "employees.edit_education_skills"),
            "can_edit_photo": user.role == "ADMIN" or has_permission(db, user, "employees.edit_photo") or has_permission(db, user, "employees.edit"),
        },
    }


@router.put("/{employee_pk}")
def update_employee(
    employee_pk: int,
    payload: EmployeeUpdate,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    emp = ensure_employee_in_scope(db, user, employee_pk)

    admin_only_fields = {
        "annual_ctc", "department_id", "category_id", "team_id",
        "reporting_manager_id", "team_leader_user_id", "employment_status",
        "is_active", "resignation_date", "exit_date",
        "bank_name", "account_holder_name", "account_number", "ifsc_code",
        "pan_number", "uan_number", "kiosk_pin",
    }
    personal_fields = {"full_name", "date_of_birth", "gender", "marital_status", "nationality"}
    contact_fields = {"personal_email", "phone", "alt_phone", "address", "permanent_address", "emergency_contact_name", "emergency_contact_phone"}
    edu_skills_fields = {"education", "qualifications", "skills", "certifications", "previous_experience", "bio"}
    sensitive_audit_fields = {"bank_name", "account_holder_name", "account_number", "ifsc_code", "pan_number", "uan_number", "kiosk_pin"}

    updates = payload.model_dump(exclude_unset=True)
    if user.role != "ADMIN":
        blocked = [f for f in updates if f in admin_only_fields]
        if blocked:
            raise HTTPException(
                status_code=403,
                detail=f"Admin authorization required to modify: {', '.join(blocked)}.",
            )
        has_broad = has_permission(db, user, "employees.edit")
        if not has_broad:
            if any(f in personal_fields for f in updates) and not has_permission(db, user, "employees.edit_personal"):
                raise HTTPException(status_code=403, detail="Permission denied: employees.edit_personal")
            if any(f in contact_fields for f in updates) and not has_permission(db, user, "employees.edit_contact"):
                raise HTTPException(status_code=403, detail="Permission denied: employees.edit_contact")
            if any(f in edu_skills_fields for f in updates) and not has_permission(db, user, "employees.edit_education_skills"):
                raise HTTPException(status_code=403, detail="Permission denied: employees.edit_education_skills")

    if "kiosk_pin" in updates:
        pin = updates.pop("kiosk_pin")
        if pin:
            if not pin.isdigit() or len(pin) < 4:
                raise HTTPException(status_code=400, detail="Kiosk PIN must be at least 4 digits")
            emp.kiosk_pin_hash = hash_password(pin)

    if "annual_ctc" in updates and updates["annual_ctc"] is not None:
        new_ctc = float(updates["annual_ctc"])
        old_ctc = float(emp.annual_ctc or 0)
        if new_ctc != old_ctc:
            db.add(SalaryRevision(
                employee_id=emp.id,
                previous_ctc=old_ctc,
                new_ctc=new_ctc,
                effective_date=date.today(),
                reason="Updated via employee profile",
                status="APPROVED",
                requested_by_id=user.id,
                approved_by_id=user.id,
            ))
            emp.monthly_gross = round(new_ctc / 12.0, 2)

    changed_summary: list[str] = []
    for k, v in updates.items():
        prev = getattr(emp, k, None)
        if prev != v:
            if k in sensitive_audit_fields:
                changed_summary.append(f"{k} (updated)")
            else:
                changed_summary.append(f"{k}: {prev} -> {v}")
            setattr(emp, k, v)

    if changed_summary:
        log_audit(
            db,
            "UPDATE_EMPLOYEE",
            "Employee",
            str(emp.id),
            user.id,
            user.email,
            f"({user.role}) " + "; ".join(changed_summary),
        )
    db.commit()
    db.refresh(emp)
    dept_map = {d.id: d.name for d in db.query(Department).all()}
    team_map = {t.id: t.name for t in db.query(Team).all()}
    user_map = {u.id: u.full_name for u in db.query(User).all()}
    return _serialize_employee(emp, dept_map, team_map, user_map, user.role == "ADMIN" or has_permission(db, user, "salary.view"))


ALLOWED_PHOTO_EXTS = {".jpg", ".jpeg", ".png", ".webp"}


@router.post("/{employee_pk}/photo")
async def upload_employee_photo(
    employee_pk: int,
    file: UploadFile = File(...),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    emp = ensure_employee_in_scope(db, user, employee_pk)
    if user.role != "ADMIN" and not (has_permission(db, user, "employees.edit_photo") or has_permission(db, user, "employees.edit")):
        raise HTTPException(status_code=403, detail="Permission denied: employees.edit_photo")

    ext = Path(file.filename or "").suffix.lower()
    if ext not in ALLOWED_PHOTO_EXTS:
        raise HTTPException(status_code=400, detail="Only JPG, JPEG, PNG, or WEBP images are allowed.")
    data = await file.read()
    if len(data) == 0:
        raise HTTPException(status_code=400, detail="Uploaded file is empty.")
    if len(data) > 5 * 1024 * 1024:
        raise HTTPException(status_code=400, detail="Profile photo must be 5 MB or smaller.")

    photos_dir = get_settings().upload_path / "employee_photos"
    photos_dir.mkdir(parents=True, exist_ok=True)
    fname = f"emp_{emp.id}_{uuid.uuid4().hex[:10]}{ext}"
    (photos_dir / fname).write_bytes(data)

    emp.photo_url = f"/api/employees/photos/{fname}"
    emp.photo_updated_by_id = user.id
    emp.photo_updated_at = utc_now()
    log_audit(db, "UPDATE_EMPLOYEE_PHOTO", "Employee", str(emp.id), user.id, user.email, f"({user.role}) Uploaded profile photo for {emp.employee_id}")
    db.commit()
    return {
        "photo_url": emp.photo_url,
        "photo_updated_at": emp.photo_updated_at.isoformat() if emp.photo_updated_at else None,
        "message": f"Profile photo updated for {emp.full_name}",
    }


@router.get("/photos/{filename}")
def get_employee_photo(filename: str):
    safe = Path(filename).name
    path = get_settings().upload_path / "employee_photos" / safe
    if not path.exists():
        raise HTTPException(status_code=404, detail="Employee photo not found")
    return FileResponse(str(path))


@router.delete("/{employee_pk}/photo")
def delete_employee_photo(
    employee_pk: int,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    emp = db.query(Employee).filter(Employee.id == employee_pk).first()
    if not emp:
        raise HTTPException(status_code=404, detail="Employee not found")
    emp.photo_url = None
    emp.photo_updated_by_id = admin.id
    emp.photo_updated_at = utc_now()
    log_audit(db, "REMOVE_EMPLOYEE_PHOTO", "Employee", str(emp.id), admin.id, admin.email, f"Removed profile photo for {emp.employee_id}")
    db.commit()
    return {"message": f"Profile photo removed for {emp.full_name}"}


@router.post("/{employee_pk}/kiosk-pin")
def set_kiosk_pin(
    employee_pk: int,
    payload: KioskPinRequest,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    emp = db.query(Employee).filter(Employee.id == employee_pk).first()
    if not emp:
        raise HTTPException(status_code=404, detail="Employee not found")
    if not payload.pin.isdigit() or len(payload.pin) < 4 or len(payload.pin) > 8:
        raise HTTPException(status_code=400, detail="PIN must be 4 to 8 digits")
    emp.kiosk_pin_hash = hash_password(payload.pin)
    log_audit(db, "SET_KIOSK_PIN", "Employee", str(emp.id), admin.id, admin.email, f"Provisioned attendance kiosk PIN for {emp.employee_id}")
    db.commit()
    return {"message": f"Attendance kiosk PIN updated for {emp.employee_id}"}


class ResignPayload(BaseModel):
    employment_status: str = "RESIGNED"  # ON_NOTICE_PERIOD, RESIGNED, TERMINATED, INACTIVE
    resignation_date: date | None = None
    exit_date: date | None = None
    reason: str | None = None


@router.post("/{employee_pk}/resign")
def process_employee_exit(
    employee_pk: int,
    payload: ResignPayload,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    allowed = {"ACTIVE", "ON_NOTICE_PERIOD", "RESIGNED", "TERMINATED", "INACTIVE"}
    st = payload.employment_status.upper()
    if st not in allowed:
        raise HTTPException(status_code=400, detail=f"Invalid status. Allowed: {', '.join(sorted(allowed))}")
    emp = db.query(Employee).filter(Employee.id == employee_pk).first()
    if not emp:
        raise HTTPException(status_code=404, detail="Employee not found")
    emp.employment_status = st
    emp.resignation_date = payload.resignation_date or emp.resignation_date or date.today()
    emp.exit_date = payload.exit_date or emp.exit_date
    emp.is_active = st in ("ACTIVE", "ON_NOTICE_PERIOD")
    log_audit(db, f"EMPLOYEE_{st}", "Employee", str(emp.id), admin.id, admin.email, payload.reason or st)
    db.commit()
    return {"message": f"Employee {emp.employee_id} marked as {st}", "employment_status": st, "is_active": emp.is_active}


class IncidentCreatePayload(BaseModel):
    incident_date: date
    category: str
    description: str
    investigation_status: str = "REPORTED"
    employee_response: str | None = None
    findings: str | None = None
    corrective_action: str | None = None


@router.get("/{employee_pk}/incidents")
def list_employee_incidents(employee_pk: int, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    rows = db.query(EmployeeIncident).filter(EmployeeIncident.employee_id == employee_pk).order_by(EmployeeIncident.created_at.desc()).all()
    user_map = {u.id: u.full_name for u in db.query(User).all()}
    return [
        {
            "id": i.id,
            "reference_number": i.reference_number,
            "incident_date": i.incident_date.isoformat(),
            "category": i.category,
            "description": i.description,
            "investigation_status": i.investigation_status,
            "employee_response": i.employee_response,
            "findings": i.findings,
            "corrective_action": i.corrective_action,
            "reported_by_name": user_map.get(i.reported_by_id),
            "created_at": i.created_at.isoformat() if i.created_at else None,
        }
        for i in rows
    ]


@router.post("/{employee_pk}/incidents", status_code=201)
def create_employee_incident(employee_pk: int, payload: IncidentCreatePayload, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    emp = db.query(Employee).filter(Employee.id == employee_pk).first()
    if not emp:
        raise HTTPException(status_code=404, detail="Employee not found")
    count = db.query(EmployeeIncident).count() + 1
    ref = f"INC-{date.today().year}-{count:04d}"
    while db.query(EmployeeIncident).filter(EmployeeIncident.reference_number == ref).first():
        count += 1
        ref = f"INC-{date.today().year}-{count:04d}"
    inc = EmployeeIncident(
        reference_number=ref,
        employee_id=emp.id,
        incident_date=payload.incident_date,
        category=payload.category,
        description=payload.description,
        investigation_status=payload.investigation_status.upper(),
        employee_response=payload.employee_response,
        findings=payload.findings,
        corrective_action=payload.corrective_action,
        reported_by_id=admin.id,
    )
    db.add(inc)
    log_audit(db, "CREATE_INCIDENT", "Employee", str(emp.id), admin.id, admin.email, f"Ref={ref}")
    db.commit()
    db.refresh(inc)
    return {"id": inc.id, "reference_number": inc.reference_number}


@router.delete("/{employee_pk}")
def delete_employee(
    employee_pk: int,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    emp = db.query(Employee).filter(Employee.id == employee_pk).first()
    if not emp:
        raise HTTPException(status_code=404, detail="Employee not found")
    emp_code = emp.employee_id
    db.delete(emp)
    log_audit(db, "DELETE_EMPLOYEE", "Employee", str(employee_pk), admin.id, admin.email, f"Deleted employee {emp_code}")
    db.commit()
    return {"message": f"Employee {emp_code} deleted"}
