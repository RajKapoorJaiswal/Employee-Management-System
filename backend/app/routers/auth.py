import hashlib
import logging
import secrets
import uuid
from pathlib import Path
import re
from datetime import date, timedelta, timezone
from fastapi import APIRouter, Depends, File, HTTPException, Request, UploadFile, status
from fastapi.responses import FileResponse
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

logger = logging.getLogger("rajevo.auth")

from app.config import get_settings
from app.database import get_db
from app.dependencies import get_current_user, get_user_permission_codes
from app.models.auth import AuthSession, LoginHistory, PasswordResetToken, User
from app.models.engagement import Notification
from app.models.organization import Employee
from app.security import (
    create_access_token, generate_token_jti, hash_password, utc_now, verify_password,
)
from app.services.audit import log_audit

router = APIRouter(prefix="/api/auth", tags=["Authentication"])


def _as_utc(dt):
    if dt is None:
        return None
    return dt.replace(tzinfo=timezone.utc) if dt.tzinfo is None else dt


def _role_redirect(role: str) -> str:
    if role == "ADMIN":
        return "/admin/dashboard"
    if role == "MANAGER":
        return "/manager/dashboard"
    return "/employee/dashboard"


class LoginRequest(BaseModel):
    email: str = Field(min_length=3, max_length=191)
    password: str = Field(min_length=1)
    remember_me: bool = False


class ChangePasswordRequest(BaseModel):
    current_password: str = Field(min_length=1)
    new_password: str = Field(min_length=8, max_length=128)


class ForgotPasswordRequest(BaseModel):
    email: str = Field(min_length=3, max_length=191)


class ResetPasswordRequest(BaseModel):
    token: str = Field(min_length=16)
    new_password: str = Field(min_length=8, max_length=128)


class ProfileUpdateRequest(BaseModel):
    full_name: str | None = None
    email: str | None = None
    personal_email: str | None = None
    phone: str | None = None
    alt_phone: str | None = None
    date_of_birth: date | None = None
    gender: str | None = None
    marital_status: str | None = None
    nationality: str | None = None
    address: str | None = None
    city: str | None = None
    state: str | None = None
    country: str | None = None
    designation: str | None = None
    education: str | None = None
    qualifications: str | None = None
    skills: str | None = None
    certifications: str | None = None
    experience: str | None = None
    bio: str | None = None
    emergency_contact_name: str | None = None
    emergency_contact_phone: str | None = None


_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
_PHONE_RE = re.compile(r"^[0-9+\-\s()]{7,20}$")


def _validate_optional_email(val: str | None, field_name: str) -> str | None:
    if val is None or val.strip() == "":
        return None
    norm = val.strip().lower()
    if not _EMAIL_RE.match(norm):
        raise HTTPException(status_code=400, detail=f"Invalid {field_name} format")
    return norm


def _validate_optional_phone(val: str | None, field_name: str) -> str | None:
    if val is None or val.strip() == "":
        return None
    clean = val.strip()
    if not _PHONE_RE.match(clean):
        raise HTTPException(status_code=400, detail=f"Invalid {field_name} format")
    return clean


def _serialize_user(db: Session, user: User) -> dict:
    perms = sorted(list(get_user_permission_codes(db, user)))
    mgr_profile = None
    if user.manager_profile:
        mgr_profile = {
            "manager_code": user.manager_profile.manager_code,
            "department_id": user.manager_profile.department_id,
            "is_team_leader": user.manager_profile.is_team_leader,
            "team_leader_responsibilities": user.manager_profile.team_leader_responsibilities,
        }
    emp_code = None
    if user.employee_record_id:
        emp = db.query(Employee.employee_id).filter(Employee.id == user.employee_record_id).first()
        emp_code = emp[0] if emp else None
    return {
        "id": user.id,
        "email": user.email,
        "full_name": user.full_name,
        "role": user.role,
        "phone": user.phone,
        "designation": user.designation,
        "avatar_url": user.avatar_url,
        "employee_record_id": user.employee_record_id,
        "employee_code": emp_code,
        "is_active": user.is_active,
        "last_login_at": user.last_login_at.isoformat() if user.last_login_at else None,
        "must_change_password": user.must_change_password,
        "permissions": perms,
        "manager_profile": mgr_profile,
    }


@router.post("/login")
def login(payload: LoginRequest, request: Request, db: Session = Depends(get_db)):
    settings = get_settings()
    ip = request.client.host if request.client else None
    ua = (request.headers.get("user-agent") or "")[:250]
    email_norm = payload.email.strip().lower()

    try:
        user = db.query(User).filter(User.email == email_norm).first()
    except SQLAlchemyError as exc:
        logger.error(
            "Login DB failure [%s] host=%s port=%s db=%s detail=%s",
            type(exc).__name__,
            settings.MYSQL_HOST,
            settings.MYSQL_PORT,
            settings.MYSQL_DATABASE,
            str(exc).replace(settings.MYSQL_PASSWORD, "***") if settings.MYSQL_PASSWORD else str(exc),
        )
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Authentication service cannot reach the database right now. Please verify MySQL is running and configured.",
        )

    if not user:
        db.add(LoginHistory(email_attempted=email_norm, success=False, reason="Unknown email", ip_address=ip, user_agent=ua))
        db.commit()
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid email or password")

    if not user.is_active:
        db.add(LoginHistory(user_id=user.id, email_attempted=email_norm, success=False, reason="Account inactive", ip_address=ip, user_agent=ua))
        db.commit()
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Your account has been deactivated. Contact Admin.")

    now = utc_now()
    if user.locked_until and _as_utc(user.locked_until) > now:
        db.add(LoginHistory(user_id=user.id, email_attempted=email_norm, success=False, reason="Account locked", ip_address=ip, user_agent=ua))
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_423_LOCKED,
            detail="Account is temporarily locked due to multiple failed login attempts. Try again later.",
        )

    if user.role not in ("ADMIN", "MANAGER"):
        db.add(LoginHistory(user_id=user.id, email_attempted=email_norm, success=False, reason="Role not permitted for portal login", ip_address=ip, user_agent=ua))
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only Admin and Manager accounts are authorized to sign in.",
        )

    if not verify_password(payload.password, user.password_hash):
        user.failed_login_attempts += 1
        if user.failed_login_attempts >= settings.MAX_FAILED_LOGIN_ATTEMPTS:
            user.locked_until = now + timedelta(minutes=settings.LOCKOUT_MINUTES)
        db.add(LoginHistory(user_id=user.id, email_attempted=email_norm, success=False, reason="Invalid password", ip_address=ip, user_agent=ua))
        db.commit()
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid email or password")

    if user.must_change_password and user.temp_password_expires_at and _as_utc(user.temp_password_expires_at) < now:
        db.add(LoginHistory(user_id=user.id, email_attempted=email_norm, success=False, reason="Temporary password expired", ip_address=ip, user_agent=ua))
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Your temporary password has expired. Please request a new reset from Admin.",
        )

    user.failed_login_attempts = 0
    user.locked_until = None
    user.last_login_at = now

    jti = generate_token_jti()
    exp_minutes = 60 * 24 * 7 if payload.remember_me else settings.ACCESS_TOKEN_EXPIRE_MINUTES
    token, expires_at = create_access_token(user.id, user.role, jti, expires_minutes=exp_minutes)

    db.add(AuthSession(
        user_id=user.id,
        jti=jti,
        remember_me=payload.remember_me,
        ip_address=ip,
        user_agent=ua,
        expires_at=expires_at,
    ))
    db.add(LoginHistory(user_id=user.id, email_attempted=email_norm, success=True, reason="Login successful", ip_address=ip, user_agent=ua))
    log_audit(db, action="LOGIN", entity_type="User", entity_id=str(user.id), actor_user_id=user.id, actor_email=user.email, ip_address=ip)
    db.commit()

    return {
        "access_token": token,
        "token_type": "bearer",
        "expires_at": expires_at.isoformat(),
        "redirect_to": _role_redirect(user.role),
        "user": _serialize_user(db, user),
    }


@router.post("/forgot-password")
def forgot_password(payload: ForgotPasswordRequest, db: Session = Depends(get_db)):
    """Email-enumeration safe forgot-password endpoint. Dev-only reset link returned when ENVIRONMENT=development."""
    settings = get_settings()
    email_norm = payload.email.strip().lower()
    generic_msg = "If an active account matches that email address, a password reset link has been prepared."
    response: dict = {"message": generic_msg}

    user = db.query(User).filter(User.email == email_norm, User.is_active == True).first()
    if user:
        raw_token = secrets.token_urlsafe(32)
        token_hash = hashlib.sha256(raw_token.encode("utf-8")).hexdigest()
        db.add(PasswordResetToken(
            user_id=user.id,
            token_hash=token_hash,
            expires_at=utc_now() + timedelta(minutes=30),
        ))
        log_audit(db, action="FORGOT_PASSWORD_REQUEST", entity_type="User", entity_id=str(user.id), actor_user_id=user.id, actor_email=user.email)
        db.commit()
        if settings.ENVIRONMENT.lower() == "development":
            response["dev_only_notice"] = "SMTP is not configured; returning a development-only reset link."
            response["dev_reset_link"] = f"/reset-password?token={raw_token}"
    return response


@router.post("/reset-password")
def reset_password(payload: ResetPasswordRequest, db: Session = Depends(get_db)):
    token_hash = hashlib.sha256(payload.token.encode("utf-8")).hexdigest()
    rec = db.query(PasswordResetToken).filter(PasswordResetToken.token_hash == token_hash).first()
    if not rec or rec.used_at is not None or _as_utc(rec.expires_at) < utc_now():
        raise HTTPException(status_code=400, detail="This password reset link is invalid or has expired.")

    user = db.query(User).filter(User.id == rec.user_id).first()
    if not user or not user.is_active:
        raise HTTPException(status_code=400, detail="Account is unavailable for password reset.")

    user.password_hash = hash_password(payload.new_password)
    user.failed_login_attempts = 0
    user.locked_until = None
    user.must_change_password = False
    user.temp_password_expires_at = None
    rec.used_at = utc_now()

    # Revoke all existing sessions for security
    db.query(AuthSession).filter(AuthSession.user_id == user.id, AuthSession.revoked_at.is_(None)).update({"revoked_at": utc_now()})
    log_audit(db, action="PASSWORD_RESET_COMPLETED", entity_type="User", entity_id=str(user.id), actor_user_id=user.id, actor_email=user.email)
    db.commit()
    return {"message": "Your password has been updated. Please sign in with your new password."}


@router.post("/logout")
def logout(request: Request, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    jti = getattr(request.state, "session_jti", None)
    if jti:
        session = db.query(AuthSession).filter(AuthSession.jti == jti).first()
        if session:
            session.revoked_at = utc_now()
    log_audit(db, action="LOGOUT", entity_type="User", entity_id=str(user.id), actor_user_id=user.id, actor_email=user.email)
    db.commit()
    return {"message": "Logged out successfully"}


@router.get("/me")
def get_me(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return _serialize_user(db, user)


@router.get("/profile-full")
def get_full_profile(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Complete Admin or Manager profile backed by live MySQL records. Missing fields remain null so UI shows 'Not provided'."""
    from app.models.lifecycle import AuditLog
    from app.models.organization import Department, Team, TeamManagerAssignment
    from app.dependencies import get_manager_team_ids, get_scoped_employee_ids

    base = _serialize_user(db, user)
    emp = db.query(Employee).filter(Employee.id == user.employee_record_id).first() if user.employee_record_id else None
    dept_map = {d.id: d.name for d in db.query(Department).all()}
    team_ids = get_manager_team_ids(db, user)
    teams_q = db.query(Team).filter(Team.id.in_(team_ids)).all() if team_ids else []
    assign_map = {
        a.team_id: a
        for a in db.query(TeamManagerAssignment).filter(TeamManagerAssignment.manager_user_id == user.id).all()
    }
    managed_teams = [
        {
            "id": t.id,
            "code": t.code,
            "name": t.name,
            "department_name": dept_map.get(t.department_id),
            "role_type": assign_map[t.id].role_type if t.id in assign_map else ("PRIMARY" if t.manager_user_id == user.id else "TEAM_LEADER"),
            "members_count": db.query(Employee).filter(Employee.team_id == t.id, Employee.is_active == True).count(),
        }
        for t in teams_q
    ]

    dept_id = (
        user.manager_profile.department_id if user.manager_profile and user.manager_profile.department_id
        else (emp.department_id if emp else None)
    )
    scoped_emp_ids = get_scoped_employee_ids(db, user)
    recent_logs = (
        db.query(AuditLog)
        .filter(AuditLog.actor_user_id == user.id)
        .order_by(AuditLog.created_at.desc())
        .limit(8)
        .all()
    )

    profile_data = {
        **base,
        "office_location": "Bengaluru, Karnataka, India",
        "department_name": dept_map.get(dept_id) if dept_id else None,
        "employment_type": emp.employment_type if emp else None,
        "employment_status": emp.employment_status if emp else ("ACTIVE" if user.is_active else "INACTIVE"),
        "joining_date": emp.joining_date.isoformat() if (emp and emp.joining_date) else None,
        "alt_phone": user.alt_phone or (emp.alt_phone if emp else None),
        "gender": user.gender or (emp.gender if emp else None),
        "date_of_birth": user.date_of_birth.isoformat() if user.date_of_birth else (emp.date_of_birth.isoformat() if (emp and emp.date_of_birth) else None),
        "marital_status": user.marital_status or (emp.marital_status if emp else None),
        "nationality": user.nationality or (emp.nationality if emp else None),
        "personal_email": user.personal_email or (emp.personal_email if emp else None),
        "address": user.address or (emp.address if emp else None),
        "city": user.city,
        "state": user.state,
        "country": user.country,
        "emergency_contact_name": user.emergency_contact_name or (emp.emergency_contact_name if emp else None),
        "emergency_contact_phone": user.emergency_contact_phone or (emp.emergency_contact_phone if emp else None),
        "education": user.education or (emp.education if emp else None),
        "qualifications": user.qualifications or (emp.qualifications if emp else None),
        "previous_experience": user.experience or (emp.previous_experience if emp else None),
        "skills": user.skills or (emp.skills if emp else None),
        "certifications": user.certifications or (emp.certifications if emp else None),
        "bio": user.bio or (user.manager_profile.bio if user.manager_profile else None) or (emp.bio if emp else None),
        "responsibilities": user.manager_profile.team_leader_responsibilities if user.manager_profile else None,
        "managed_teams": managed_teams if user.role == "MANAGER" else [],
        "managed_employees_count": len(scoped_emp_ids) if user.role == "MANAGER" else db.query(Employee).filter(Employee.is_active == True).count(),
        "recent_activities": [
            {
                "id": l.id,
                "action": l.action,
                "entity_type": l.entity_type,
                "details": l.details,
                "created_at": l.created_at.isoformat() if l.created_at else None,
            }
            for l in recent_logs
        ],
    }

    if user.role == "ADMIN":
        profile_data["admin_stats"] = {
            "total_employees": db.query(Employee).count(),
            "active_employees": db.query(Employee).filter(Employee.is_active == True).count(),
            "total_managers": db.query(User).filter(User.role == "MANAGER", User.is_active == True).count(),
            "total_departments": db.query(Department).count(),
            "total_teams": db.query(Team).count(),
        }

    return profile_data


@router.put("/me")
def update_me(payload: ProfileUpdateRequest, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    updates = payload.model_dump(exclude_unset=True)
    changed: list[str] = []

    if "full_name" in updates:
        if not updates["full_name"] or not updates["full_name"].strip():
            raise HTTPException(status_code=400, detail="Full name cannot be empty")
        val = updates["full_name"].strip()
        if val != user.full_name:
            changed.append(f"full_name: {user.full_name} -> {val}")
            user.full_name = val

    if "email" in updates and updates["email"] is not None:
        if user.role != "ADMIN":
            raise HTTPException(status_code=403, detail="Only Admin can change their login email directly")
        new_email = _validate_optional_email(updates["email"], "official email")
        if new_email and new_email != user.email:
            dup = db.query(User).filter(User.email == new_email, User.id != user.id).first()
            if dup:
                raise HTTPException(status_code=400, detail="An account with this official email already exists")
            changed.append(f"email: {user.email} -> {new_email}")
            user.email = new_email

    if "personal_email" in updates:
        val = _validate_optional_email(updates["personal_email"], "personal email")
        if val != user.personal_email:
            changed.append("personal_email")
            user.personal_email = val

    if "phone" in updates:
        val = _validate_optional_phone(updates["phone"], "phone number")
        if val != user.phone:
            changed.append("phone")
            user.phone = val

    if "alt_phone" in updates:
        val = _validate_optional_phone(updates["alt_phone"], "alternate phone number")
        if val != user.alt_phone:
            changed.append("alt_phone")
            user.alt_phone = val

    if "emergency_contact_phone" in updates:
        val = _validate_optional_phone(updates["emergency_contact_phone"], "emergency contact phone")
        if val != user.emergency_contact_phone:
            changed.append("emergency_contact_phone")
            user.emergency_contact_phone = val

    if "designation" in updates and user.role == "ADMIN":
        val = (updates["designation"] or "").strip() or None
        if val != user.designation:
            changed.append("designation")
            user.designation = val

    simple_fields = [
        "date_of_birth", "gender", "marital_status", "nationality",
        "address", "city", "state", "country",
        "education", "qualifications", "skills", "certifications",
        "experience", "bio", "emergency_contact_name",
    ]
    for f in simple_fields:
        if f in updates:
            raw = updates[f]
            val = raw.strip() or None if isinstance(raw, str) else raw
            if val != getattr(user, f):
                changed.append(f)
                setattr(user, f, val)

    if changed:
        log_audit(
            db,
            action="UPDATE_PROFILE",
            entity_type="User",
            entity_id=str(user.id),
            actor_user_id=user.id,
            actor_email=user.email,
            details=f"Updated ({user.role}): {', '.join(changed)}",
        )
    db.commit()
    db.refresh(user)
    return get_full_profile(user, db)


@router.post("/change-password")
def change_password(payload: ChangePasswordRequest, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    if not verify_password(payload.current_password, user.password_hash):
        raise HTTPException(status_code=400, detail="Current password is incorrect")
    user.password_hash = hash_password(payload.new_password)
    user.must_change_password = False
    user.temp_password_expires_at = None
    log_audit(db, action="CHANGE_PASSWORD", entity_type="User", entity_id=str(user.id), actor_user_id=user.id, actor_email=user.email)
    db.commit()
    return {"message": "Password changed successfully"}


@router.post("/me/avatar")
async def upload_my_avatar(
    file: UploadFile = File(...),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    ext = Path(file.filename or "").suffix.lower()
    if ext not in {".png", ".jpg", ".jpeg", ".webp"}:
        raise HTTPException(status_code=400, detail="Only PNG, JPG, JPEG, or WEBP images are allowed.")
    data = await file.read()
    if len(data) > 5 * 1024 * 1024:
        raise HTTPException(status_code=400, detail="Profile photo must be 5 MB or smaller.")
    avatars_dir = get_settings().upload_path / "avatars"
    avatars_dir.mkdir(parents=True, exist_ok=True)
    fname = f"user_{user.id}_{uuid.uuid4().hex[:10]}{ext}"
    (avatars_dir / fname).write_bytes(data)
    user.avatar_url = f"/api/auth/avatars/{fname}"
    log_audit(db, action="UPDATE_AVATAR", entity_type="User", entity_id=str(user.id), actor_user_id=user.id, actor_email=user.email)
    db.commit()
    return {"avatar_url": user.avatar_url}


@router.get("/avatars/{filename}")
def get_avatar(filename: str):
    safe = Path(filename).name
    path = get_settings().upload_path / "avatars" / safe
    if not path.exists():
        raise HTTPException(status_code=404, detail="Avatar not found")
    return FileResponse(str(path))


@router.get("/login-history")
def login_history(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    q = db.query(LoginHistory)
    if user.role != "ADMIN":
        q = q.filter(LoginHistory.user_id == user.id)
    rows = q.order_by(LoginHistory.created_at.desc()).limit(100).all()
    return [
        {
            "id": r.id,
            "user_id": r.user_id,
            "email_attempted": r.email_attempted,
            "success": r.success,
            "reason": r.reason,
            "ip_address": r.ip_address,
            "created_at": r.created_at.isoformat() if r.created_at else None,
        }
        for r in rows
    ]


@router.get("/notifications")
def list_notifications(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    rows = (
        db.query(Notification)
        .filter(Notification.user_id == user.id)
        .order_by(Notification.created_at.desc())
        .limit(50)
        .all()
    )
    return [
        {
            "id": n.id,
            "title": n.title,
            "message": n.message,
            "link": n.link,
            "is_read": n.is_read,
            "created_at": n.created_at.isoformat() if n.created_at else None,
        }
        for n in rows
    ]


@router.post("/notifications/{notification_id}/read")
def mark_notification_read(notification_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    n = db.query(Notification).filter(Notification.id == notification_id, Notification.user_id == user.id).first()
    if not n:
        raise HTTPException(status_code=404, detail="Notification not found")
    n.is_read = True
    db.commit()
    return {"message": "Marked as read"}


@router.post("/notifications/read-all")
def mark_all_notifications_read(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    db.query(Notification).filter(Notification.user_id == user.id, Notification.is_read == False).update({"is_read": True})
    db.commit()
    return {"message": "All notifications marked as read"}
