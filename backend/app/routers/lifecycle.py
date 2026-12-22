import csv
import io
import json
import os
import uuid
from datetime import date
from pathlib import Path
from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse, StreamingResponse
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.config import get_settings
from app.database import get_db
from app.dependencies import get_current_user, has_permission, require_admin
from app.models.attendance import AttendanceRecord
from app.models.auth import User
from app.models.leave import LeaveApplication
from app.models.lifecycle import (
    ApprovalRequest, AuditLog, Document, OffboardingRecord, OnboardingRecord,
)
from app.models.organization import Department, Employee, Team
from app.security import utc_now
from app.services.audit import log_audit

router = APIRouter(prefix="/api/lifecycle", tags=["Lifecycle, Requests, Documents & Audit"])

ALLOWED_EXTENSIONS = {".pdf", ".png", ".jpg", ".jpeg", ".doc", ".docx", ".txt", ".csv"}


class OnboardingPayload(BaseModel):
    full_name: str
    email: str
    joining_date: date
    department_id: int | None = None
    team_id: int | None = None
    offer_status: str = "OFFERED"
    documents_verified: bool = False
    account_provisioned: bool = False
    checklist_notes: str | None = None
    status: str = "IN_PROGRESS"


class OffboardingPayload(BaseModel):
    employee_id: int
    resignation_date: date
    last_working_date: date | None = None
    notice_period_days: int = 30
    exit_interview_notes: str | None = None
    assets_returned: bool = False
    access_revoked: bool = False
    final_settlement_status: str = "PENDING"
    status: str = "IN_PROGRESS"


class ApprovalRequestCreate(BaseModel):
    request_type: str  # TEAM_CREATE, TEAM_ADD_EMPLOYEE, TEAM_TRANSFER, PROMOTION, SALARY_REVISION, INCENTIVE, OVERTIME, HIRING
    department_id: int | None = None
    team_id: int | None = None
    employee_id: int | None = None
    title: str
    details: str
    payload_json: str | None = None


class ApprovalReviewPayload(BaseModel):
    decision: str  # APPROVED / REJECTED
    reviewer_comments: str | None = None


@router.get("/onboarding")
def list_onboarding(admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    dept_map = {d.id: d.name for d in db.query(Department).all()}
    rows = db.query(OnboardingRecord).order_by(OnboardingRecord.created_at.desc()).all()
    return [
        {
            "id": r.id, "full_name": r.full_name, "email": r.email,
            "joining_date": r.joining_date.isoformat(), "department_name": dept_map.get(r.department_id),
            "offer_status": r.offer_status, "documents_verified": r.documents_verified,
            "account_provisioned": r.account_provisioned, "status": r.status,
            "checklist_notes": r.checklist_notes, "is_demo": r.is_demo,
        }
        for r in rows
    ]


@router.post("/onboarding", status_code=201)
def create_onboarding(payload: OnboardingPayload, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    r = OnboardingRecord(**payload.model_dump())
    db.add(r)
    db.commit()
    db.refresh(r)
    return {"id": r.id}


@router.get("/offboarding")
def list_offboarding(admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    emp_map = {e.id: e.full_name for e in db.query(Employee).all()}
    rows = db.query(OffboardingRecord).order_by(OffboardingRecord.created_at.desc()).all()
    return [
        {
            "id": r.id, "employee_id": r.employee_id, "employee_name": emp_map.get(r.employee_id, "Unknown"),
            "resignation_date": r.resignation_date.isoformat(),
            "last_working_date": r.last_working_date.isoformat() if r.last_working_date else None,
            "notice_period_days": r.notice_period_days, "assets_returned": r.assets_returned,
            "access_revoked": r.access_revoked, "final_settlement_status": r.final_settlement_status,
            "status": r.status, "exit_interview_notes": r.exit_interview_notes, "is_demo": r.is_demo,
        }
        for r in rows
    ]


@router.post("/offboarding", status_code=201)
def create_offboarding(payload: OffboardingPayload, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    r = OffboardingRecord(**payload.model_dump())
    db.add(r)
    emp = db.query(Employee).filter(Employee.id == payload.employee_id).first()
    if emp:
        emp.employment_status = "OFFBOARDING"
        emp.resignation_date = payload.resignation_date
        emp.exit_date = payload.last_working_date
    db.commit()
    db.refresh(r)
    return {"id": r.id}


@router.get("/requests")
def list_approval_requests(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    q = db.query(ApprovalRequest)
    if user.role == "MANAGER":
        q = q.filter(ApprovalRequest.requested_by_id == user.id)
    rows = q.order_by(ApprovalRequest.created_at.desc()).all()
    user_map = {u.id: u.full_name for u in db.query(User).all()}
    emp_map = {e.id: e.full_name for e in db.query(Employee).all()}
    dept_map = {d.id: d.name for d in db.query(Department).all()}
    team_map = {t.id: t.name for t in db.query(Team).all()}
    return [
        {
            "id": r.id, "request_type": r.request_type,
            "department_id": r.department_id, "department_name": dept_map.get(r.department_id) if r.department_id else None,
            "team_id": r.team_id, "team_name": team_map.get(r.team_id) if r.team_id else None,
            "employee_id": r.employee_id,
            "employee_name": emp_map.get(r.employee_id) if r.employee_id else None,
            "requested_by_name": user_map.get(r.requested_by_id),
            "title": r.title, "details": r.details, "payload_json": r.payload_json, "status": r.status,
            "reviewed_by_name": user_map.get(r.reviewed_by_id) if r.reviewed_by_id else None,
            "reviewed_at": r.reviewed_at.isoformat() if r.reviewed_at else None,
            "reviewer_comments": r.reviewer_comments,
            "created_at": r.created_at.isoformat() if r.created_at else None,
        }
        for r in rows
    ]


@router.post("/requests", status_code=201)
def create_approval_request(payload: ApprovalRequestCreate, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    r = ApprovalRequest(**payload.model_dump(), requested_by_id=user.id, status="PENDING")
    db.add(r)
    log_audit(db, "SUBMIT_REQUEST", "ApprovalRequest", None, user.id, user.email, f"{payload.request_type}: {payload.title}")
    db.commit()
    db.refresh(r)
    return {"id": r.id}


@router.post("/requests/{req_id}/review")
def review_approval_request(req_id: int, payload: ApprovalReviewPayload, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    r = db.query(ApprovalRequest).filter(ApprovalRequest.id == req_id).first()
    if not r:
        raise HTTPException(status_code=404, detail="Request not found")
    if r.status != "PENDING":
        raise HTTPException(status_code=400, detail="Only pending requests can be reviewed")
    decision = payload.decision.upper()
    if decision not in ("APPROVED", "REJECTED"):
        raise HTTPException(status_code=400, detail="Decision must be APPROVED or REJECTED")

    applied_note = ""
    if decision == "APPROVED":
        extra = {}
        if r.payload_json:
            try:
                extra = json.loads(r.payload_json)
            except Exception:
                extra = {}

        if r.request_type == "TEAM_CREATE":
            dept_id = r.department_id or extra.get("department_id")
            team_name = (extra.get("team_name") or r.title).strip()
            if dept_id:
                last_t = db.query(Team.id).order_by(Team.id.desc()).first()
                seq = (last_t[0] if last_t else 0) + 1
                code = (extra.get("code") or f"T-REQ-{seq:03d}").upper()
                while db.query(Team).filter(Team.code == code).first():
                    seq += 1
                    code = f"T-REQ-{seq:03d}"
                new_team = Team(
                    code=code, name=team_name, description=extra.get("description") or r.details,
                    department_id=int(dept_id), manager_user_id=r.requested_by_id, is_active=True,
                )
                db.add(new_team)
                db.flush()
                r.team_id = new_team.id
                for eid in extra.get("employee_ids") or []:
                    emp = db.query(Employee).filter(Employee.id == int(eid)).first()
                    if emp:
                        emp.team_id = new_team.id
                        emp.department_id = int(dept_id)
                        emp.reporting_manager_id = r.requested_by_id
                applied_note = f"Created team {new_team.name} ({new_team.code})"
                log_audit(db, "TEAM_CREATED_FROM_APPROVAL", "Team", str(new_team.id), admin.id, admin.email, applied_note)

        elif r.request_type in ("TEAM_ADD_EMPLOYEE", "TEAM_TRANSFER"):
            if r.employee_id and r.team_id:
                emp = db.query(Employee).filter(Employee.id == r.employee_id).first()
                team = db.query(Team).filter(Team.id == r.team_id).first()
                if emp and team:
                    prev_team = emp.team_id
                    emp.team_id = team.id
                    emp.department_id = team.department_id
                    if team.manager_user_id:
                        emp.reporting_manager_id = team.manager_user_id
                    applied_note = f"Employee {emp.employee_id} moved team {prev_team} -> {team.id} ({team.name})"
                    log_audit(db, "TEAM_ASSIGNMENT_APPROVED", "Employee", str(emp.id), admin.id, admin.email, applied_note)

    r.status = decision
    r.reviewed_by_id = admin.id
    r.reviewer_comments = payload.reviewer_comments
    r.reviewed_at = utc_now()
    log_audit(db, "REVIEW_REQUEST", "ApprovalRequest", str(r.id), admin.id, admin.email, f"{decision} {applied_note}".strip())
    db.commit()
    return {"message": f"Request {decision.lower()}", "applied": applied_note}


# --- DOCUMENTS ---
@router.get("/documents")
def list_documents(employee_id: int | None = None, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    if user.role == "MANAGER" and not has_permission(db, user, "employees.documents"):
        raise HTTPException(status_code=403, detail="Permission denied: employees.documents")
    q = db.query(Document)
    if employee_id:
        q = q.filter(Document.employee_id == employee_id)
    rows = q.order_by(Document.created_at.desc()).limit(200).all()
    emp_map = {e.id: e.full_name for e in db.query(Employee).all()}
    return [
        {
            "id": d.id, "employee_id": d.employee_id, "employee_name": emp_map.get(d.employee_id),
            "category": d.category, "original_filename": d.original_filename,
            "content_type": d.content_type, "size_bytes": d.size_bytes,
            "created_at": d.created_at.isoformat() if d.created_at else None,
        }
        for d in rows
    ]


@router.post("/documents", status_code=201)
async def upload_document(
    file: UploadFile = File(...),
    employee_id: int | None = Form(default=None),
    category: str = Form(default="OTHER"),
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    settings = get_settings()
    if not file.filename:
        raise HTTPException(status_code=400, detail="Missing filename")
    ext = Path(file.filename).suffix.lower()
    if ext not in ALLOWED_EXTENSIONS:
        raise HTTPException(status_code=400, detail=f"File type {ext} not allowed")
    content = await file.read()
    max_bytes = settings.MAX_UPLOAD_SIZE_MB * 1024 * 1024
    if len(content) > max_bytes:
        raise HTTPException(status_code=400, detail=f"File exceeds {settings.MAX_UPLOAD_SIZE_MB}MB limit")

    stored_name = f"{uuid.uuid4().hex}{ext}"
    dest = settings.upload_path / stored_name
    dest.write_bytes(content)

    doc = Document(
        employee_id=employee_id,
        category=category.upper(),
        original_filename=os.path.basename(file.filename)[:250],
        stored_filename=stored_name,
        content_type=file.content_type or "application/octet-stream",
        size_bytes=len(content),
        uploaded_by_id=admin.id,
    )
    db.add(doc)
    log_audit(db, "UPLOAD_DOCUMENT", "Document", None, admin.id, admin.email, doc.original_filename)
    db.commit()
    db.refresh(doc)
    return {"id": doc.id, "original_filename": doc.original_filename}


@router.get("/documents/{doc_id}/download")
def download_document(doc_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    if user.role == "MANAGER" and not has_permission(db, user, "employees.documents"):
        raise HTTPException(status_code=403, detail="Permission denied: employees.documents")
    doc = db.query(Document).filter(Document.id == doc_id).first()
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found")
    path = get_settings().upload_path / doc.stored_filename
    if not path.exists():
        raise HTTPException(status_code=404, detail="File not found on disk")
    return FileResponse(path=str(path), filename=doc.original_filename, media_type=doc.content_type)


# --- REPORTS & AUDIT LOGS ---
@router.get("/audit-logs")
def list_audit_logs(
    action: str | None = None,
    entity_type: str | None = None,
    search: str | None = None,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    q = db.query(AuditLog)
    if action:
        q = q.filter(AuditLog.action == action.upper())
    if entity_type:
        q = q.filter(AuditLog.entity_type == entity_type)
    rows = q.order_by(AuditLog.created_at.desc()).limit(300).all()
    users = {u.id: u for u in db.query(User).all()}
    users_by_email = {u.email.lower(): u for u in users.values()}
    depts = {d.id: d.name for d in db.query(Department).all()}
    emps = {e.id: e for e in db.query(Employee).all()}

    out = []
    for l in rows:
        u = users.get(l.actor_user_id) or (users_by_email.get(l.actor_email.lower()) if l.actor_email else None)
        actor_name = u.full_name if u else (l.actor_email or "System")
        actor_role = u.role if u else "SYSTEM"
        if u and u.role == "ADMIN":
            dept_desig = f"Company Administration — {u.designation or 'Administrator'}"
        elif u:
            dname = depts.get(u.manager_profile.department_id) if (u.manager_profile and u.manager_profile.department_id) else "Unassigned Dept"
            dept_desig = f"{dname} — {u.designation or 'Manager'}"
        else:
            dept_desig = "System Process"

        entity_label = f"{l.entity_type} #{l.entity_id}" if l.entity_id else l.entity_type
        if l.entity_type == "User" and l.entity_id and str(l.entity_id).isdigit():
            target_u = users.get(int(l.entity_id))
            if target_u:
                entity_label = f"{target_u.role.title()} ({target_u.full_name})"
        elif l.entity_type == "Employee" and l.entity_id and str(l.entity_id).isdigit():
            target_e = emps.get(int(l.entity_id))
            if target_e:
                entity_label = f"{target_e.full_name} ({target_e.employee_id})"

        item = {
            "id": l.id,
            "actor_user_id": l.actor_user_id,
            "actor_email": l.actor_email,
            "actor_full_name": actor_name,
            "actor_role": actor_role,
            "actor_department_designation": dept_desig,
            "action": l.action,
            "entity_type": l.entity_type,
            "entity_id": l.entity_id,
            "entity_label": entity_label,
            "result": "Success",
            "created_at": l.created_at.isoformat() if l.created_at else None,
        }
        if search:
            s = search.strip().lower()
            if s not in actor_name.lower() and s not in dept_desig.lower() and s not in (l.actor_email or "").lower() and s not in l.action.lower() and s not in entity_label.lower():
                continue
        out.append(item)
    return out


@router.get("/reports/summary")
def reports_summary(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    if user.role == "MANAGER" and not has_permission(db, user, "reports.view"):
        raise HTTPException(status_code=403, detail="Permission denied: reports.view")
    return {
        "employees_total": db.query(Employee).count(),
        "employees_active": db.query(Employee).filter(Employee.is_active == True).count(),
        "departments_total": db.query(Department).count(),
        "teams_total": db.query(Team).count(),
        "attendance_records": db.query(AttendanceRecord).count(),
        "leave_applications": db.query(LeaveApplication).count(),
        "leave_approved": db.query(LeaveApplication).filter(LeaveApplication.status == "APPROVED").count(),
    }


@router.get("/reports/attendance-csv")
def export_attendance_csv(admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    rows = db.query(AttendanceRecord).order_by(AttendanceRecord.attendance_date.desc()).limit(1000).all()
    emp_map = {e.id: e for e in db.query(Employee).all()}
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["Date", "Employee ID", "Employee Name", "Status", "Working Hours", "Source", "GPS Verified"])
    for r in rows:
        e = emp_map.get(r.employee_id)
        w.writerow([
            r.attendance_date.isoformat(), e.employee_id if e else "", e.full_name if e else "",
            r.status, float(r.working_hours), r.source, "Yes" if r.is_gps_verified else "No",
        ])
    buf.seek(0)
    return StreamingResponse(
        iter([buf.getvalue()]),
        media_type="text/csv",
        headers={"Content-Disposition": "attachment; filename=rajevo_attendance_report.csv"},
    )
