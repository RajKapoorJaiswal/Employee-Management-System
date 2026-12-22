from datetime import date, datetime, timezone
from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.config import get_settings
from app.database import get_db
from app.dependencies import (
    get_current_user, get_scoped_employee_ids, has_permission, require_admin,
)
from app.models.attendance import (
    AttendanceAttemptLog, AttendanceCorrection, AttendanceRecord, OfficeLocation,
)
from app.models.auth import User
from app.models.organization import Employee
from app.security import haversine_distance_meters, utc_now, verify_password
from app.services.audit import log_audit
from app.services.constants import INITIAL_OFFICE_ADDRESS, INITIAL_OFFICE_NAME, INITIAL_GEOFENCE_RADIUS_METERS

router = APIRouter(prefix="/api/attendance", tags=["Attendance & GPS"])


def _get_or_create_office(db: Session) -> OfficeLocation:
    office = db.query(OfficeLocation).first()
    if not office:
        office = OfficeLocation(
            name=INITIAL_OFFICE_NAME,
            address=INITIAL_OFFICE_ADDRESS,
            city="Bengaluru",
            state="Karnataka",
            country="India",
            latitude=None,
            longitude=None,
            radius_meters=INITIAL_GEOFENCE_RADIUS_METERS,
            max_accuracy_meters=200,
            geofence_enabled=True,
            is_verified=False,
        )
        db.add(office)
        db.commit()
        db.refresh(office)
    return office


class OfficeSettingsUpdate(BaseModel):
    name: str
    address: str
    latitude: float | None = None
    longitude: float | None = None
    radius_meters: int = 1000
    max_accuracy_meters: int = 200
    geofence_enabled: bool = True
    is_verified: bool = False
    shift_start_time: str = "09:30"
    shift_end_time: str = "18:30"
    grace_minutes: int = 15


class KioskActionRequest(BaseModel):
    employee_id: str
    pin: str
    latitude: float | None = None
    longitude: float | None = None
    accuracy_meters: float | None = None


class ManualAttendanceRequest(BaseModel):
    employee_id: int
    attendance_date: date
    status: str = "PRESENT"
    notes: str | None = None


class BulkAttendanceEntry(BaseModel):
    employee_id: int
    status: str
    notes: str | None = None


class BulkAttendanceRequest(BaseModel):
    attendance_date: date
    entries: list[BulkAttendanceEntry]


class CorrectionRequest(BaseModel):
    employee_id: int
    attendance_date: date
    requested_status: str
    reason: str


class CorrectionReviewRequest(BaseModel):
    decision: str  # APPROVED / REJECTED
    reviewer_comments: str | None = None


@router.get("/office-settings")
def get_office_settings(admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    o = _get_or_create_office(db)
    return {
        "id": o.id,
        "name": o.name,
        "address": o.address,
        "city": o.city,
        "state": o.state,
        "country": o.country,
        "latitude": o.latitude,
        "longitude": o.longitude,
        "radius_meters": o.radius_meters,
        "max_accuracy_meters": o.max_accuracy_meters,
        "geofence_enabled": o.geofence_enabled,
        "is_verified": o.is_verified,
        "shift_start_time": o.shift_start_time,
        "shift_end_time": o.shift_end_time,
        "grace_minutes": o.grace_minutes,
        "verified_at": o.verified_at.isoformat() if o.verified_at else None,
    }


@router.put("/office-settings")
def update_office_settings(payload: OfficeSettingsUpdate, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    if payload.radius_meters < 50 or payload.radius_meters > 5000:
        raise HTTPException(status_code=400, detail="Permitted radius must be between 50 and 5,000 metres")
    if payload.latitude is not None and not (-90 <= payload.latitude <= 90):
        raise HTTPException(status_code=400, detail="Invalid latitude")
    if payload.longitude is not None and not (-180 <= payload.longitude <= 180):
        raise HTTPException(status_code=400, detail="Invalid longitude")

    o = _get_or_create_office(db)
    o.name = payload.name.strip()
    o.address = payload.address.strip()
    o.latitude = payload.latitude
    o.longitude = payload.longitude
    o.radius_meters = payload.radius_meters
    o.max_accuracy_meters = payload.max_accuracy_meters
    o.geofence_enabled = payload.geofence_enabled
    o.shift_start_time = payload.shift_start_time
    o.shift_end_time = payload.shift_end_time
    o.grace_minutes = payload.grace_minutes
    if payload.is_verified and payload.latitude is not None and payload.longitude is not None:
        o.is_verified = True
        o.verified_by_id = admin.id
        o.verified_at = utc_now()
    elif not payload.is_verified:
        o.is_verified = False

    log_audit(db, "UPDATE_OFFICE_LOCATION", "OfficeLocation", str(o.id), admin.id, admin.email, f"radius={o.radius_meters}m, geofence={o.geofence_enabled}")
    db.commit()
    return {"message": "Office location settings saved", "is_verified": o.is_verified}


def _validate_kiosk_gps(db: Session, office: OfficeLocation, emp_code: str, action: str, payload: KioskActionRequest, ip: str | None):
    if not office.geofence_enabled:
        return None, False

    if office.latitude is None or office.longitude is None:
        db.add(AttendanceAttemptLog(
            employee_code=emp_code, action=action, accepted=False,
            rejection_reason="Office GPS coordinates have not been verified by Admin yet",
            latitude=payload.latitude, longitude=payload.longitude, accuracy_meters=payload.accuracy_meters, ip_address=ip,
        ))
        db.commit()
        raise HTTPException(
            status_code=400,
            detail="Office GPS coordinates are not yet configured by Admin. Contact HR/Admin or request a manual attendance correction.",
        )

    if payload.latitude is None or payload.longitude is None:
        db.add(AttendanceAttemptLog(
            employee_code=emp_code, action=action, accepted=False,
            rejection_reason="Browser GPS coordinates missing or permission denied",
            ip_address=ip,
        ))
        db.commit()
        raise HTTPException(status_code=400, detail="GPS location permission is required to mark attendance.")

    if payload.accuracy_meters is not None and payload.accuracy_meters > office.max_accuracy_meters:
        db.add(AttendanceAttemptLog(
            employee_code=emp_code, action=action, accepted=False,
            rejection_reason=f"Poor GPS accuracy ({payload.accuracy_meters}m > {office.max_accuracy_meters}m)",
            latitude=payload.latitude, longitude=payload.longitude, accuracy_meters=payload.accuracy_meters, ip_address=ip,
        ))
        db.commit()
        raise HTTPException(status_code=400, detail=f"GPS accuracy is too low ({round(payload.accuracy_meters)}m). Move to an open area and retry.")

    dist = haversine_distance_meters(office.latitude, office.longitude, payload.latitude, payload.longitude)
    if dist > office.radius_meters:
        db.add(AttendanceAttemptLog(
            employee_code=emp_code, action=action, accepted=False,
            rejection_reason=f"Outside geofence radius ({dist}m > {office.radius_meters}m)",
            latitude=payload.latitude, longitude=payload.longitude, accuracy_meters=payload.accuracy_meters,
            distance_meters=dist, ip_address=ip,
        ))
        db.commit()
        raise HTTPException(
            status_code=403,
            detail=f"You are {round(dist)}m from the Bengaluru office (allowed: {office.radius_meters}m). Attendance rejected.",
        )
    return dist, True


def _require_kiosk_enabled():
    settings = get_settings()
    if not settings.ENABLE_KIOSK_ENDPOINTS or settings.ENVIRONMENT.lower() != "development":
        raise HTTPException(status_code=404, detail="Not found")


@router.get("/kiosk/status", dependencies=[Depends(_require_kiosk_enabled)])
def kiosk_status(db: Session = Depends(get_db)):
    o = _get_or_create_office(db)
    return {
        "company": "Rajevo Private Limited",
        "office_address": o.address,
        "geofence_enabled": o.geofence_enabled,
        "radius_meters": o.radius_meters,
        "coordinates_configured": o.latitude is not None and o.longitude is not None,
    }


@router.post("/kiosk/check-in", dependencies=[Depends(_require_kiosk_enabled)])
def kiosk_check_in(payload: KioskActionRequest, request: Request, db: Session = Depends(get_db)):
    ip = request.client.host if request.client else None
    emp_code = payload.employee_id.strip().upper()
    emp = db.query(Employee).filter(Employee.employee_id == emp_code, Employee.is_active == True).first()
    if not emp or not emp.kiosk_pin_hash or not verify_password(payload.pin, emp.kiosk_pin_hash):
        db.add(AttendanceAttemptLog(employee_code=emp_code, action="CHECK_IN", accepted=False, rejection_reason="Invalid Employee ID or PIN", ip_address=ip))
        db.commit()
        raise HTTPException(status_code=401, detail="Invalid Employee ID or attendance PIN")

    office = _get_or_create_office(db)
    distance_m, gps_verified = _validate_kiosk_gps(db, office, emp_code, "CHECK_IN", payload, ip)

    today = date.today()
    existing = db.query(AttendanceRecord).filter(
        AttendanceRecord.employee_id == emp.id, AttendanceRecord.attendance_date == today
    ).first()
    if existing and existing.check_in_at is not None:
        raise HTTPException(status_code=400, detail="Already checked in today")

    now = utc_now()
    rec = existing or AttendanceRecord(employee_id=emp.id, attendance_date=today)
    rec.check_in_at = now
    rec.check_in_lat = payload.latitude
    rec.check_in_lng = payload.longitude
    rec.check_in_accuracy_m = payload.accuracy_meters
    rec.check_in_distance_m = distance_m
    rec.status = "PRESENT"
    rec.source = "KIOSK_GPS"
    rec.is_gps_verified = gps_verified
    db.add(rec)
    db.add(AttendanceAttemptLog(
        employee_code=emp_code, action="CHECK_IN", accepted=True,
        latitude=payload.latitude, longitude=payload.longitude, accuracy_meters=payload.accuracy_meters,
        distance_meters=distance_m, ip_address=ip,
    ))
    db.commit()
    return {
        "message": "Check-in recorded successfully",
        "attendance_date": today.isoformat(),
        "check_in_at": now.isoformat(),
        "distance_meters": distance_m,
        "gps_verified": gps_verified,
    }


@router.post("/kiosk/check-out", dependencies=[Depends(_require_kiosk_enabled)])
def kiosk_check_out(payload: KioskActionRequest, request: Request, db: Session = Depends(get_db)):
    ip = request.client.host if request.client else None
    emp_code = payload.employee_id.strip().upper()
    emp = db.query(Employee).filter(Employee.employee_id == emp_code, Employee.is_active == True).first()
    if not emp or not emp.kiosk_pin_hash or not verify_password(payload.pin, emp.kiosk_pin_hash):
        db.add(AttendanceAttemptLog(employee_code=emp_code, action="CHECK_OUT", accepted=False, rejection_reason="Invalid Employee ID or PIN", ip_address=ip))
        db.commit()
        raise HTTPException(status_code=401, detail="Invalid Employee ID or attendance PIN")

    office = _get_or_create_office(db)
    distance_m, gps_verified = _validate_kiosk_gps(db, office, emp_code, "CHECK_OUT", payload, ip)

    today = date.today()
    rec = db.query(AttendanceRecord).filter(
        AttendanceRecord.employee_id == emp.id, AttendanceRecord.attendance_date == today
    ).first()
    if not rec or not rec.check_in_at:
        raise HTTPException(status_code=400, detail="No valid check-in found for today")
    if rec.check_out_at:
        raise HTTPException(status_code=400, detail="Already checked out today")

    now = utc_now()
    rec.check_out_at = now
    rec.check_out_lat = payload.latitude
    rec.check_out_lng = payload.longitude
    rec.check_out_accuracy_m = payload.accuracy_meters
    rec.check_out_distance_m = distance_m
    check_in_utc = rec.check_in_at.replace(tzinfo=timezone.utc) if rec.check_in_at.tzinfo is None else rec.check_in_at
    hrs = max(0.0, (now - check_in_utc).total_seconds() / 3600.0 - rec.break_minutes / 60.0)
    rec.working_hours = round(hrs, 2)
    rec.overtime_hours = round(max(0.0, hrs - 8.5), 2)
    if hrs < 4.5:
        rec.status = "HALF_DAY"

    db.add(AttendanceAttemptLog(
        employee_code=emp_code, action="CHECK_OUT", accepted=True,
        latitude=payload.latitude, longitude=payload.longitude, accuracy_meters=payload.accuracy_meters,
        distance_meters=distance_m, ip_address=ip,
    ))
    db.commit()
    return {
        "message": "Check-out recorded successfully",
        "attendance_date": today.isoformat(),
        "check_out_at": now.isoformat(),
        "working_hours": float(rec.working_hours),
        "distance_meters": distance_m,
    }


@router.get("/records")
def list_attendance_records(
    date_from: date | None = Query(default=None),
    date_to: date | None = Query(default=None),
    employee_id: int | None = Query(default=None),
    status: str | None = Query(default=None),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if user.role == "MANAGER" and not has_permission(db, user, "attendance.view"):
        raise HTTPException(status_code=403, detail="Permission denied: attendance.view")
    q = db.query(AttendanceRecord)
    if user.role == "MANAGER":
        scoped = get_scoped_employee_ids(db, user)
        if not scoped:
            return []
        q = q.filter(AttendanceRecord.employee_id.in_(scoped))
    if date_from:
        q = q.filter(AttendanceRecord.attendance_date >= date_from)
    if date_to:
        q = q.filter(AttendanceRecord.attendance_date <= date_to)
    if employee_id:
        q = q.filter(AttendanceRecord.employee_id == employee_id)
    if status:
        q = q.filter(AttendanceRecord.status == status.upper())
    rows = q.order_by(AttendanceRecord.attendance_date.desc(), AttendanceRecord.id.desc()).limit(250).all()
    emp_map = {e.id: e for e in db.query(Employee).all()}
    show_gps = user.role == "ADMIN" or has_permission(db, user, "attendance.gps_view")

    return [
        {
            "id": r.id,
            "employee_id": r.employee_id,
            "employee_code": emp_map[r.employee_id].employee_id if r.employee_id in emp_map else "",
            "employee_name": emp_map[r.employee_id].full_name if r.employee_id in emp_map else "Unknown",
            "attendance_date": r.attendance_date.isoformat(),
            "check_in_at": r.check_in_at.isoformat() if r.check_in_at else None,
            "check_out_at": r.check_out_at.isoformat() if r.check_out_at else None,
            "working_hours": float(r.working_hours),
            "overtime_hours": float(r.overtime_hours),
            "status": r.status,
            "source": r.source,
            "is_gps_verified": r.is_gps_verified,
            "check_in_distance_m": r.check_in_distance_m if show_gps else None,
            "check_in_lat": r.check_in_lat if show_gps else None,
            "check_in_lng": r.check_in_lng if show_gps else None,
            "notes": r.notes,
            "is_demo": r.is_demo,
        }
        for r in rows
    ]


@router.post("/manual")
def mark_manual_attendance(payload: ManualAttendanceRequest, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    if user.role == "MANAGER" and not has_permission(db, user, "attendance.manage"):
        raise HTTPException(status_code=403, detail="Permission denied: attendance.manage")
    if user.role == "MANAGER" and payload.employee_id not in get_scoped_employee_ids(db, user):
        raise HTTPException(status_code=403, detail="Employee is outside your scope")
    rec = db.query(AttendanceRecord).filter(
        AttendanceRecord.employee_id == payload.employee_id,
        AttendanceRecord.attendance_date == payload.attendance_date,
    ).first()
    if not rec:
        rec = AttendanceRecord(employee_id=payload.employee_id, attendance_date=payload.attendance_date)
    rec.status = payload.status.upper()
    rec.source = "MANUAL"
    rec.notes = payload.notes
    db.add(rec)
    log_audit(db, "MANUAL_ATTENDANCE", "AttendanceRecord", str(payload.employee_id), user.id, user.email, f"{payload.attendance_date} -> {rec.status}")
    db.commit()
    return {"message": "Attendance record saved"}


ALLOWED_ATTENDANCE_STATUSES = {
    "PRESENT", "ABSENT", "PAID_LEAVE", "UNPAID_LEAVE", "SICK_LEAVE", "HALF_DAY", "HOLIDAY",
}


@router.post("/bulk-mark")
def bulk_mark_attendance(payload: BulkAttendanceRequest, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Admin can mark/override company-wide attendance.
    Managers can mark ONLY employees within their authorized team scope (and need attendance.correct to edit an existing mark).
    """
    is_admin = user.role == "ADMIN"
    if not is_admin:
        if not (has_permission(db, user, "attendance.manage") or has_permission(db, user, "attendance.mark") or has_permission(db, user, "attendance.view")):
            raise HTTPException(status_code=403, detail="Permission denied: you are not authorized to mark attendance")
        scoped_ids = get_scoped_employee_ids(db, user)
        if not scoped_ids:
            raise HTTPException(status_code=403, detail="You have no assigned team members to mark attendance for")
        can_correct = has_permission(db, user, "attendance.correct")
    else:
        scoped_ids = None
        can_correct = True

    saved = 0
    for entry in payload.entries:
        if not is_admin and entry.employee_id not in scoped_ids:
            raise HTTPException(
                status_code=403,
                detail=f"Employee #{entry.employee_id} is outside your authorized team scope. You can only mark your own team members.",
            )
        st = entry.status.upper()
        if st not in ALLOWED_ATTENDANCE_STATUSES:
            raise HTTPException(status_code=400, detail=f"Invalid attendance status: {st}")
        rec = db.query(AttendanceRecord).filter(
            AttendanceRecord.employee_id == entry.employee_id,
            AttendanceRecord.attendance_date == payload.attendance_date,
        ).first()
        prev_status = rec.status if rec else "UNMARKED"
        if rec and prev_status != st and not can_correct:
            raise HTTPException(
                status_code=403,
                detail="Attendance for this employee is already marked. Correction requires Admin-granted attendance.correct permission.",
            )
        if not rec:
            rec = AttendanceRecord(employee_id=entry.employee_id, attendance_date=payload.attendance_date)
        rec.status = st
        rec.source = "MANUAL" if is_admin else "MANAGER_MANUAL"
        rec.notes = entry.notes
        db.add(rec)
        if prev_status != st:
            log_audit(
                db, "ATTENDANCE_SUBMITTED" if prev_status == "UNMARKED" else "ATTENDANCE_CORRECTED",
                "Employee", str(entry.employee_id), user.id, user.email,
                f"{payload.attendance_date}: {prev_status} -> {st}",
            )
        saved += 1
    db.commit()
    return {"message": f"Saved attendance for {saved} employee(s)", "saved": saved}


@router.get("/team-summary")
def team_attendance_summary(
    attendance_date: date | None = Query(default=None),
    team_id: int | None = Query(default=None),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    target_date = attendance_date or date.today()
    q = db.query(Employee).filter(Employee.is_active == True)
    if user.role == "MANAGER":
        scoped = get_scoped_employee_ids(db, user)
        if not scoped:
            return {
                "date": target_date.isoformat(), "total": 0, "present": 0, "absent": 0,
                "paid_leave": 0, "unpaid_leave": 0, "sick_leave": 0, "half_day": 0, "holiday": 0,
                "late": 0, "unmarked": 0, "attendance_percentage": 0.0,
            }
        q = q.filter(Employee.id.in_(scoped))
    if team_id:
        q = q.filter(Employee.team_id == team_id)
    emps = q.all()
    emp_ids = [e.id for e in emps]
    recs = db.query(AttendanceRecord).filter(
        AttendanceRecord.attendance_date == target_date,
        AttendanceRecord.employee_id.in_(emp_ids) if emp_ids else False,
    ).all() if emp_ids else []
    present = sum(1 for r in recs if r.status == "PRESENT")
    late = sum(1 for r in recs if r.status == "LATE")
    paid_leave = sum(1 for r in recs if r.status == "PAID_LEAVE")
    unpaid_leave = sum(1 for r in recs if r.status == "UNPAID_LEAVE")
    sick_leave = sum(1 for r in recs if r.status == "SICK_LEAVE")
    half_day = sum(1 for r in recs if r.status == "HALF_DAY")
    holiday = sum(1 for r in recs if r.status == "HOLIDAY")
    absent = sum(1 for r in recs if r.status == "ABSENT")
    total = len(emps)
    weighted = present + late + paid_leave + sick_leave + holiday + (0.5 * half_day)
    pct = round((weighted / total) * 100, 1) if total else 0.0
    return {
        "date": target_date.isoformat(),
        "total": total,
        "present": present,
        "absent": absent,
        "paid_leave": paid_leave,
        "unpaid_leave": unpaid_leave,
        "sick_leave": sick_leave,
        "half_day": half_day,
        "holiday": holiday,
        "late": late,
        "unmarked": max(0, total - len(recs)),
        "attendance_percentage": pct,
    }


@router.get("/monthly-report")
def monthly_attendance_report(
    year: int = Query(default=2026),
    month: int = Query(default=12, ge=1, le=12),
    team_id: int | None = Query(default=None),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    import calendar
    start_d = date(year, month, 1)
    end_d = date(year, month, calendar.monthrange(year, month)[1])
    q = db.query(Employee).filter(Employee.is_active == True)
    if user.role == "MANAGER":
        scoped = get_scoped_employee_ids(db, user)
        if not scoped:
            return []
        q = q.filter(Employee.id.in_(scoped))
    if team_id:
        q = q.filter(Employee.team_id == team_id)
    emps = q.order_by(Employee.full_name.asc()).all()
    emp_ids = [e.id for e in emps]
    recs = db.query(AttendanceRecord).filter(
        AttendanceRecord.attendance_date >= start_d,
        AttendanceRecord.attendance_date <= end_d,
        AttendanceRecord.employee_id.in_(emp_ids) if emp_ids else False,
    ).all() if emp_ids else []
    by_emp: dict[int, list[AttendanceRecord]] = {}
    for r in recs:
        by_emp.setdefault(r.employee_id, []).append(r)

    out = []
    for e in emps:
        er = by_emp.get(e.id, [])
        out.append({
            "employee_id": e.id,
            "employee_code": e.employee_id,
            "full_name": e.full_name,
            "present": sum(1 for r in er if r.status in ("PRESENT", "LATE")),
            "absent": sum(1 for r in er if r.status == "ABSENT"),
            "paid_leave": sum(1 for r in er if r.status == "PAID_LEAVE"),
            "unpaid_leave": sum(1 for r in er if r.status == "UNPAID_LEAVE"),
            "sick_leave": sum(1 for r in er if r.status == "SICK_LEAVE"),
            "half_day": sum(1 for r in er if r.status == "HALF_DAY"),
            "holiday": sum(1 for r in er if r.status == "HOLIDAY"),
            "total_records": len(er),
        })
    return out


@router.get("/attempts")
def list_attendance_attempts(admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    rows = db.query(AttendanceAttemptLog).order_by(AttendanceAttemptLog.created_at.desc()).limit(100).all()
    return [
        {
            "id": r.id,
            "employee_code": r.employee_code,
            "action": r.action,
            "accepted": r.accepted,
            "rejection_reason": r.rejection_reason,
            "distance_meters": r.distance_meters,
            "accuracy_meters": r.accuracy_meters,
            "created_at": r.created_at.isoformat() if r.created_at else None,
        }
        for r in rows
    ]


@router.get("/corrections")
def list_corrections(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    q = db.query(AttendanceCorrection)
    if user.role == "MANAGER":
        scoped = get_scoped_employee_ids(db, user)
        if not scoped:
            return []
        q = q.filter(AttendanceCorrection.employee_id.in_(scoped))
    rows = q.order_by(AttendanceCorrection.created_at.desc()).limit(100).all()
    emp_map = {e.id: e.full_name for e in db.query(Employee).all()}
    return [
        {
            "id": c.id,
            "employee_id": c.employee_id,
            "employee_name": emp_map.get(c.employee_id, "Unknown"),
            "attendance_date": c.attendance_date.isoformat(),
            "requested_status": c.requested_status,
            "reason": c.reason,
            "status": c.status,
            "reviewer_comments": c.reviewer_comments,
            "created_at": c.created_at.isoformat() if c.created_at else None,
        }
        for c in rows
    ]


@router.post("/corrections", status_code=201)
def create_correction(payload: CorrectionRequest, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    if user.role == "MANAGER" and payload.employee_id not in get_scoped_employee_ids(db, user):
        raise HTTPException(status_code=403, detail="Employee is outside your scope")
    c = AttendanceCorrection(
        employee_id=payload.employee_id,
        attendance_date=payload.attendance_date,
        requested_status=payload.requested_status.upper(),
        reason=payload.reason,
        requested_by_id=user.id,
        status="PENDING",
    )
    db.add(c)
    db.commit()
    db.refresh(c)
    return {"id": c.id, "message": "Attendance correction submitted"}


@router.post("/corrections/{correction_id}/review")
def review_correction(
    correction_id: int,
    payload: CorrectionReviewRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if user.role == "MANAGER" and not has_permission(db, user, "attendance.correct"):
        raise HTTPException(status_code=403, detail="Permission denied: attendance.correct")
    c = db.query(AttendanceCorrection).filter(AttendanceCorrection.id == correction_id).first()
    if not c:
        raise HTTPException(status_code=404, detail="Correction request not found")
    decision = payload.decision.upper()
    if decision not in ("APPROVED", "REJECTED"):
        raise HTTPException(status_code=400, detail="Decision must be APPROVED or REJECTED")
    c.status = decision
    c.reviewed_by_id = user.id
    c.reviewer_comments = payload.reviewer_comments
    c.reviewed_at = utc_now()
    if decision == "APPROVED":
        rec = db.query(AttendanceRecord).filter(
            AttendanceRecord.employee_id == c.employee_id,
            AttendanceRecord.attendance_date == c.attendance_date,
        ).first()
        if not rec:
            rec = AttendanceRecord(employee_id=c.employee_id, attendance_date=c.attendance_date)
        rec.status = c.requested_status
        rec.source = "MANUAL"
        rec.notes = f"Approved correction: {c.reason}"
        db.add(rec)
    log_audit(db, "REVIEW_ATTENDANCE_CORRECTION", "AttendanceCorrection", str(c.id), user.id, user.email, decision)
    db.commit()
    return {"message": f"Correction {decision.lower()}"}
