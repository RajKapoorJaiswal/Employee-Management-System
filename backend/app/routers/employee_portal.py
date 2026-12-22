import io
from datetime import date, timezone
import qrcode
from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import StreamingResponse
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies import get_current_user
from app.models.attendance import AttendanceAttemptLog, AttendanceRecord, OfficeLocation
from app.models.auth import User
from app.models.engagement import Announcement, TrainingEnrollment, TrainingProgram
from app.models.leave import LeaveApplication, LeaveBalance, LeaveType
from app.models.lifecycle import Document
from app.models.operations import Project, Task
from app.models.organization import Department, Employee, Team
from app.models.payroll import PayrollPeriod, PayrollRecord, Payslip
from app.security import haversine_distance_meters, utc_now
from app.services.audit import log_audit

router = APIRouter(prefix="/api/employee", tags=["Employee Portal"])


def _get_own_employee(db: Session, user: User) -> Employee:
    if not user.employee_record_id:
        raise HTTPException(status_code=404, detail="No employee record is linked to this account.")
    emp = db.query(Employee).filter(Employee.id == user.employee_record_id).first()
    if not emp:
        raise HTTPException(status_code=404, detail="Linked employee record not found.")
    return emp


class EmployeeSelfUpdate(BaseModel):
    phone: str | None = None
    personal_email: str | None = None
    emergency_contact_name: str | None = None
    emergency_contact_phone: str | None = None
    address: str | None = None


class EmployeeAttendanceAction(BaseModel):
    latitude: float | None = None
    longitude: float | None = None
    accuracy_meters: float | None = None


class EmployeeLeaveRequest(BaseModel):
    leave_type_id: int
    start_date: date
    end_date: date
    reason: str


class TaskProgressUpdate(BaseModel):
    progress: int
    status: str


@router.get("/dashboard")
def employee_dashboard(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    emp = _get_own_employee(db, user)
    today = date.today()
    dept = db.query(Department).filter(Department.id == emp.department_id).first() if emp.department_id else None
    team = db.query(Team).filter(Team.id == emp.team_id).first() if emp.team_id else None
    mgr = db.query(User).filter(User.id == emp.reporting_manager_id).first() if emp.reporting_manager_id else None
    tl = db.query(User).filter(User.id == emp.team_leader_user_id).first() if emp.team_leader_user_id else None

    today_att = db.query(AttendanceRecord).filter(
        AttendanceRecord.employee_id == emp.id, AttendanceRecord.attendance_date == today
    ).first()
    balances = db.query(LeaveBalance).filter(LeaveBalance.employee_id == emp.id, LeaveBalance.year == today.year).all()
    lt_map = {t.id: t.name for t in db.query(LeaveType).all()}
    total_leave_left = sum(max(0.0, float(b.entitled_days) - float(b.used_days) - float(b.pending_days)) for b in balances)

    tasks = db.query(Task).filter(Task.assigned_employee_id == emp.id).order_by(Task.deadline.asc()).all()
    pending_tasks = [t for t in tasks if t.status != "DONE"]
    announcements = db.query(Announcement).filter(Announcement.is_active == True).order_by(Announcement.publish_date.desc()).limit(5).all()
    projects = db.query(Project).filter(Project.team_id == emp.team_id).all() if emp.team_id else []

    return {
        "employee": {
            "id": emp.id,
            "employee_id": emp.employee_id,
            "full_name": emp.full_name,
            "company_email": emp.company_email,
            "designation": emp.designation,
            "department_name": dept.name if dept else "Unassigned",
            "team_name": team.name if team else "Unassigned",
            "manager_name": mgr.full_name if mgr else "Unassigned",
            "team_leader_name": tl.full_name if tl else None,
            "joining_date": emp.joining_date.isoformat() if emp.joining_date else None,
        },
        "today_attendance": {
            "status": today_att.status if today_att else "NOT_MARKED",
            "check_in_at": today_att.check_in_at.isoformat() if today_att and today_att.check_in_at else None,
            "check_out_at": today_att.check_out_at.isoformat() if today_att and today_att.check_out_at else None,
            "working_hours": float(today_att.working_hours) if today_att else 0.0,
        },
        "leave_summary": {
            "total_available": round(total_leave_left, 1),
            "balances": [
                {
                    "leave_type_name": lt_map.get(b.leave_type_id, "Leave"),
                    "available": round(max(0.0, float(b.entitled_days) - float(b.used_days) - float(b.pending_days)), 1),
                    "used": float(b.used_days),
                }
                for b in balances
            ],
        },
        "pending_tasks_count": len(pending_tasks),
        "pending_tasks": [
            {"id": t.id, "title": t.title, "status": t.status, "priority": t.priority, "progress": t.progress, "deadline": t.deadline.isoformat() if t.deadline else None}
            for t in pending_tasks[:5]
        ],
        "projects": [{"id": p.id, "name": p.name, "status": p.status, "progress": p.progress} for p in projects],
        "announcements": [
            {"id": a.id, "title": a.title, "category": a.category, "publish_date": a.publish_date.isoformat()}
            for a in announcements
        ],
    }


@router.get("/profile")
def get_my_profile(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    emp = _get_own_employee(db, user)
    dept = db.query(Department).filter(Department.id == emp.department_id).first() if emp.department_id else None
    team = db.query(Team).filter(Team.id == emp.team_id).first() if emp.team_id else None
    return {
        "employee_id": emp.employee_id,
        "full_name": emp.full_name,
        "company_email": emp.company_email,
        "personal_email": emp.personal_email,
        "phone": emp.phone,
        "emergency_contact_name": emp.emergency_contact_name,
        "emergency_contact_phone": emp.emergency_contact_phone,
        "address": emp.address,
        "designation": emp.designation,
        "department_name": dept.name if dept else None,
        "team_name": team.name if team else None,
        "joining_date": emp.joining_date.isoformat() if emp.joining_date else None,
        "skills": emp.skills,
        "certifications": emp.certifications,
    }


@router.put("/profile")
def update_my_profile(payload: EmployeeSelfUpdate, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    emp = _get_own_employee(db, user)
    for k, v in payload.model_dump(exclude_unset=True).items():
        setattr(emp, k, v)
    log_audit(db, "EMPLOYEE_SELF_UPDATE", "Employee", str(emp.id), user.id, user.email)
    db.commit()
    return {"message": "Personal details updated successfully"}


@router.get("/qr-code")
def get_employee_qr(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    emp = _get_own_employee(db, user)
    qr = qrcode.QRCode(box_size=8, border=2)
    qr.add_data(f"RAJEVO-EMP:{emp.employee_id}")
    qr.make(fit=True)
    img = qr.make_image(fill_color="#0B162C", back_color="white")
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    buf.seek(0)
    return StreamingResponse(buf, media_type="image/png")


@router.get("/attendance")
def my_attendance_history(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    emp = _get_own_employee(db, user)
    rows = (
        db.query(AttendanceRecord)
        .filter(AttendanceRecord.employee_id == emp.id)
        .order_by(AttendanceRecord.attendance_date.desc())
        .limit(60)
        .all()
    )
    return [
        {
            "id": r.id,
            "attendance_date": r.attendance_date.isoformat(),
            "check_in_at": r.check_in_at.isoformat() if r.check_in_at else None,
            "check_out_at": r.check_out_at.isoformat() if r.check_out_at else None,
            "working_hours": float(r.working_hours),
            "status": r.status,
            "source": r.source,
            "is_gps_verified": r.is_gps_verified,
        }
        for r in rows
    ]


def _check_optional_geofence(db: Session, emp_code: str, action: str, payload: EmployeeAttendanceAction, ip: str | None):
    office = db.query(OfficeLocation).first()
    if not office or not office.geofence_enabled or office.latitude is None or office.longitude is None:
        return None, False
    if payload.latitude is None or payload.longitude is None:
        return None, False
    dist = haversine_distance_meters(office.latitude, office.longitude, payload.latitude, payload.longitude)
    if dist > office.radius_meters:
        db.add(AttendanceAttemptLog(
            employee_code=emp_code, action=action, accepted=False,
            rejection_reason=f"Outside geofence ({round(dist)}m > {office.radius_meters}m)",
            latitude=payload.latitude, longitude=payload.longitude, distance_meters=dist, ip_address=ip,
        ))
        db.commit()
        raise HTTPException(status_code=403, detail=f"You are {round(dist)}m from the office (limit: {office.radius_meters}m).")
    return dist, True


@router.post("/attendance/check-in")
def employee_check_in(payload: EmployeeAttendanceAction, request: Request, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    emp = _get_own_employee(db, user)
    today = date.today()
    existing = db.query(AttendanceRecord).filter(
        AttendanceRecord.employee_id == emp.id, AttendanceRecord.attendance_date == today
    ).first()
    if existing and existing.check_in_at:
        raise HTTPException(status_code=400, detail="You have already checked in today.")

    ip = request.client.host if request.client else None
    dist, gps_ok = _check_optional_geofence(db, emp.employee_id, "CHECK_IN", payload, ip)

    now = utc_now()
    rec = existing or AttendanceRecord(employee_id=emp.id, attendance_date=today)
    rec.check_in_at = now
    rec.check_in_lat = payload.latitude
    rec.check_in_lng = payload.longitude
    rec.check_in_accuracy_m = payload.accuracy_meters
    rec.check_in_distance_m = dist
    rec.status = "PRESENT"
    rec.source = "EMPLOYEE_PORTAL"
    rec.is_gps_verified = gps_ok
    db.add(rec)
    log_audit(db, "EMPLOYEE_CHECK_IN", "AttendanceRecord", str(emp.id), user.id, user.email, ip_address=ip)
    db.commit()
    return {"message": "Checked in successfully", "check_in_at": now.isoformat(), "status": "PRESENT"}


@router.post("/attendance/check-out")
def employee_check_out(payload: EmployeeAttendanceAction, request: Request, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    emp = _get_own_employee(db, user)
    today = date.today()
    rec = db.query(AttendanceRecord).filter(
        AttendanceRecord.employee_id == emp.id, AttendanceRecord.attendance_date == today
    ).first()
    if not rec or not rec.check_in_at:
        raise HTTPException(status_code=400, detail="No check-in found for today. Please check in first.")
    if rec.check_out_at:
        raise HTTPException(status_code=400, detail="You have already checked out today.")

    now = utc_now()
    rec.check_out_at = now
    ci = rec.check_in_at.replace(tzinfo=timezone.utc) if rec.check_in_at.tzinfo is None else rec.check_in_at
    hrs = max(0.0, (now - ci).total_seconds() / 3600.0)
    rec.working_hours = round(hrs, 2)
    rec.overtime_hours = round(max(0.0, hrs - 8.5), 2)
    log_audit(db, "EMPLOYEE_CHECK_OUT", "AttendanceRecord", str(emp.id), user.id, user.email)
    db.commit()
    return {"message": "Checked out successfully", "check_out_at": now.isoformat(), "working_hours": float(rec.working_hours)}


@router.get("/leave")
def my_leave(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    emp = _get_own_employee(db, user)
    today = date.today()
    lt_map = {t.id: t.name for t in db.query(LeaveType).all()}
    balances = db.query(LeaveBalance).filter(LeaveBalance.employee_id == emp.id, LeaveBalance.year == today.year).all()
    apps = db.query(LeaveApplication).filter(LeaveApplication.employee_id == emp.id).order_by(LeaveApplication.created_at.desc()).all()
    types = db.query(LeaveType).filter(LeaveType.is_active == True).all()
    return {
        "types": [{"id": t.id, "name": t.name, "annual_entitlement": float(t.annual_entitlement)} for t in types],
        "balances": [
            {
                "id": b.id, "leave_type_name": lt_map.get(b.leave_type_id, "Leave"),
                "entitled_days": float(b.entitled_days), "used_days": float(b.used_days),
                "pending_days": float(b.pending_days),
                "available_days": float(b.entitled_days) - float(b.used_days) - float(b.pending_days),
            }
            for b in balances
        ],
        "applications": [
            {
                "id": a.id, "leave_type_name": lt_map.get(a.leave_type_id, "Leave"),
                "start_date": a.start_date.isoformat(), "end_date": a.end_date.isoformat(),
                "days_count": float(a.days_count), "reason": a.reason, "status": a.status,
                "reviewer_comments": a.reviewer_comments,
            }
            for a in apps
        ],
    }


@router.post("/leave", status_code=201)
def employee_apply_leave(payload: EmployeeLeaveRequest, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    emp = _get_own_employee(db, user)
    if payload.end_date < payload.start_date:
        raise HTTPException(status_code=400, detail="End date cannot be before start date")
    overlap = db.query(LeaveApplication).filter(
        LeaveApplication.employee_id == emp.id,
        LeaveApplication.status.in_(["PENDING", "APPROVED"]),
        LeaveApplication.start_date <= payload.end_date,
        LeaveApplication.end_date >= payload.start_date,
    ).first()
    if overlap:
        raise HTTPException(status_code=400, detail="You already have an overlapping leave request for those dates.")
    days_count = float((payload.end_date - payload.start_date).days + 1)
    lt = db.query(LeaveType).filter(LeaveType.id == payload.leave_type_id).first()
    if not lt:
        raise HTTPException(status_code=404, detail="Leave type not found")
    bal = db.query(LeaveBalance).filter(
        LeaveBalance.employee_id == emp.id, LeaveBalance.leave_type_id == lt.id, LeaveBalance.year == payload.start_date.year
    ).first()
    if bal:
        avail = float(bal.entitled_days) - float(bal.used_days) - float(bal.pending_days)
        if lt.is_paid and days_count > avail:
            raise HTTPException(status_code=400, detail=f"Insufficient leave balance ({avail} days available).")
        bal.pending_days = float(bal.pending_days) + days_count
    rec = LeaveApplication(
        employee_id=emp.id, leave_type_id=lt.id,
        start_date=payload.start_date, end_date=payload.end_date,
        days_count=days_count, reason=payload.reason.strip(),
        status="PENDING", applied_by_id=user.id,
    )
    db.add(rec)
    db.commit()
    return {"id": rec.id, "message": "Leave request submitted"}


@router.get("/tasks")
def my_tasks(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    emp = _get_own_employee(db, user)
    proj_map = {p.id: p.name for p in db.query(Project).all()}
    rows = db.query(Task).filter(Task.assigned_employee_id == emp.id).order_by(Task.deadline.asc()).all()
    return [
        {
            "id": t.id, "title": t.title, "project_name": proj_map.get(t.project_id),
            "priority": t.priority, "deadline": t.deadline.isoformat() if t.deadline else None,
            "status": t.status, "progress": t.progress,
        }
        for t in rows
    ]


@router.patch("/tasks/{task_id}")
def update_my_task(task_id: int, payload: TaskProgressUpdate, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    emp = _get_own_employee(db, user)
    t = db.query(Task).filter(Task.id == task_id, Task.assigned_employee_id == emp.id).first()
    if not t:
        raise HTTPException(status_code=404, detail="Task not found in your assignments")
    t.progress = max(0, min(100, payload.progress))
    t.status = payload.status.upper() if payload.status.upper() in ("TODO", "IN_PROGRESS", "REVIEW", "DONE") else t.status
    if t.status == "DONE":
        t.progress = 100
    db.commit()
    return {"message": "Task updated"}


@router.get("/payslips")
def my_payslips(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    emp = _get_own_employee(db, user)
    rows = db.query(PayrollRecord).filter(PayrollRecord.employee_id == emp.id).order_by(PayrollRecord.id.desc()).all()
    periods = {p.id: p.label for p in db.query(PayrollPeriod).all()}
    slips = {s.payroll_record_id: s.payslip_number for s in db.query(Payslip).all()}
    return [
        {
            "id": r.id,
            "period_label": periods.get(r.period_id, "Period"),
            "payslip_number": slips.get(r.id),
            "gross_salary": float(r.gross_salary),
            "total_deductions": float(r.total_deductions),
            "net_salary": float(r.net_salary),
            "payment_status": r.payment_status,
        }
        for r in rows
    ]


@router.get("/documents")
def my_documents(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    emp = _get_own_employee(db, user)
    rows = db.query(Document).filter(Document.employee_id == emp.id).order_by(Document.created_at.desc()).all()
    return [
        {"id": d.id, "category": d.category, "original_filename": d.original_filename, "size_bytes": d.size_bytes}
        for d in rows
    ]


@router.get("/training")
def my_training(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    emp = _get_own_employee(db, user)
    enrolls = db.query(TrainingEnrollment).filter(TrainingEnrollment.employee_id == emp.id).all()
    prog_map = {p.id: p for p in db.query(TrainingProgram).all()}
    return [
        {
            "id": e.id,
            "title": prog_map[e.program_id].title if e.program_id in prog_map else "Program",
            "trainer_name": prog_map[e.program_id].trainer_name if e.program_id in prog_map else None,
            "completion_status": e.completion_status,
            "certification_note": e.certification_note,
        }
        for e in enrolls
    ]
