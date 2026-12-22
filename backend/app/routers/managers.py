from datetime import timedelta
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies import require_admin
from app.models.auth import Permission, PermissionHistory, User, UserPermission
from app.models.organization import (
    Department, Employee, ManagerDepartmentAssignment, ManagerProfile, Team,
)
from app.security import hash_password, utc_now
from app.services.audit import log_audit

router = APIRouter(prefix="/api/managers", tags=["Managers & Permissions"])


def _next_manager_code(db: Session) -> str:
    last = db.query(ManagerProfile.id).order_by(ManagerProfile.id.desc()).first()
    seq = (last[0] if last else 0) + 1
    code = f"RJ-MGR-{seq:03d}"
    while db.query(ManagerProfile).filter(ManagerProfile.manager_code == code).first():
        seq += 1
        code = f"RJ-MGR-{seq:03d}"
    return code


def _serialize_manager(db: Session, user: User) -> dict:
    profile = user.manager_profile
    dept_map = {d.id: d.name for d in db.query(Department).all()}
    assigned_dept_ids = [
        r[0] for r in db.query(ManagerDepartmentAssignment.department_id)
        .filter(ManagerDepartmentAssignment.manager_user_id == user.id).all()
    ]
    if profile and profile.department_id and profile.department_id not in assigned_dept_ids:
        assigned_dept_ids.append(profile.department_id)
    assigned_teams = db.query(Team).filter(
        (Team.manager_user_id == user.id) | (Team.team_leader_user_id == user.id)
    ).all()
    assigned_emp_count = db.query(Employee).filter(
        (Employee.reporting_manager_id == user.id) | (Employee.team_leader_user_id == user.id)
    ).count()
    granted_perms = [
        r[0] for r in db.query(Permission.code)
        .join(UserPermission, UserPermission.permission_id == Permission.id)
        .filter(UserPermission.user_id == user.id, UserPermission.granted == True)
        .all()
    ]
    return {
        "id": user.id,
        "manager_code": profile.manager_code if profile else None,
        "full_name": user.full_name,
        "email": user.email,
        "phone": user.phone,
        "designation": user.designation,
        "department_id": profile.department_id if profile else None,
        "department_name": dept_map.get(profile.department_id) if profile else None,
        "assigned_department_ids": assigned_dept_ids,
        "assigned_departments": [dept_map.get(did) for did in assigned_dept_ids if did in dept_map],
        "assigned_teams": [{"id": t.id, "name": t.name, "is_leader": t.team_leader_user_id == user.id} for t in assigned_teams],
        "assigned_employees_count": assigned_emp_count,
        "is_team_leader": profile.is_team_leader if profile else False,
        "team_leader_responsibilities": profile.team_leader_responsibilities if profile else None,
        "is_active": user.is_active,
        "permissions": sorted(granted_perms),
        "last_login_at": user.last_login_at.isoformat() if user.last_login_at else None,
        "is_demo": user.is_demo,
    }


class ManagerCreate(BaseModel):
    full_name: str
    email: EmailStr
    password: str = Field(min_length=8)
    phone: str | None = None
    designation: str = "Engineering Manager"
    department_id: int | None = None
    assigned_department_ids: list[int] = []
    is_team_leader: bool = False
    team_leader_responsibilities: str | None = None
    permissions: list[str] = ["employees.view", "attendance.view", "leave.view"]


class ManagerUpdate(BaseModel):
    full_name: str | None = None
    phone: str | None = None
    designation: str | None = None
    department_id: int | None = None
    assigned_department_ids: list[int] | None = None
    is_team_leader: bool | None = None
    team_leader_responsibilities: str | None = None
    is_active: bool | None = None


class PermissionUpdateRequest(BaseModel):
    permissions: list[str]
    scope: str = "ASSIGNED"
    notes: str | None = None


class ResetPasswordRequest(BaseModel):
    new_password: str = Field(min_length=8, max_length=128)


@router.get("")
def list_managers(admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    users = db.query(User).filter(User.role == "MANAGER").order_by(User.full_name.asc()).all()
    return [_serialize_manager(db, u) for u in users]


@router.get("/permissions/catalog")
def list_permission_catalog(admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    perms = db.query(Permission).order_by(Permission.category.asc(), Permission.code.asc()).all()
    return [
        {"id": p.id, "code": p.code, "name": p.name, "category": p.category, "description": p.description}
        for p in perms
    ]


@router.post("", status_code=201)
def create_manager(payload: ManagerCreate, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    email_norm = payload.email.lower()
    if db.query(User).filter(User.email == email_norm).first():
        raise HTTPException(status_code=400, detail="An account with this email already exists")

    user = User(
        email=email_norm,
        full_name=payload.full_name.strip(),
        password_hash=hash_password(payload.password),
        role="MANAGER",
        phone=payload.phone,
        designation=payload.designation.strip(),
        is_active=True,
    )
    db.add(user)
    db.flush()

    profile = ManagerProfile(
        user_id=user.id,
        manager_code=_next_manager_code(db),
        department_id=payload.department_id,
        is_team_leader=payload.is_team_leader,
        team_leader_responsibilities=payload.team_leader_responsibilities,
    )
    db.add(profile)

    dept_ids = set(payload.assigned_department_ids)
    if payload.department_id:
        dept_ids.add(payload.department_id)
    for did in dept_ids:
        db.add(ManagerDepartmentAssignment(manager_user_id=user.id, department_id=did))

    all_perms = {p.code: p for p in db.query(Permission).all()}
    for code in payload.permissions:
        if code in all_perms:
            db.add(UserPermission(user_id=user.id, permission_id=all_perms[code].id, granted=True, granted_by_id=admin.id))
            db.add(PermissionHistory(user_id=user.id, permission_code=code, action="GRANTED", changed_by_id=admin.id, notes="Initial manager creation"))

    log_audit(db, "CREATE_MANAGER", "User", str(user.id), admin.id, admin.email, f"Created Manager {user.email}")
    db.commit()
    db.refresh(user)
    return _serialize_manager(db, user)


@router.put("/{manager_user_id}")
def update_manager(manager_user_id: int, payload: ManagerUpdate, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    user = db.query(User).filter(User.id == manager_user_id, User.role == "MANAGER").first()
    if not user:
        raise HTTPException(status_code=404, detail="Manager not found")
    profile = user.manager_profile
    if not profile:
        profile = ManagerProfile(user_id=user.id, manager_code=_next_manager_code(db))
        db.add(profile)
        db.flush()

    if payload.full_name is not None:
        user.full_name = payload.full_name.strip()
    if payload.phone is not None:
        user.phone = payload.phone
    if payload.designation is not None:
        user.designation = payload.designation.strip()
    if payload.is_active is not None:
        user.is_active = payload.is_active
    if payload.department_id is not None:
        profile.department_id = payload.department_id
    if payload.is_team_leader is not None:
        profile.is_team_leader = payload.is_team_leader
    if payload.team_leader_responsibilities is not None:
        profile.team_leader_responsibilities = payload.team_leader_responsibilities
    if payload.assigned_department_ids is not None:
        db.query(ManagerDepartmentAssignment).filter(ManagerDepartmentAssignment.manager_user_id == user.id).delete()
        for did in set(payload.assigned_department_ids):
            db.add(ManagerDepartmentAssignment(manager_user_id=user.id, department_id=did))

    log_audit(db, "UPDATE_MANAGER", "User", str(user.id), admin.id, admin.email, f"Updated Manager {user.email}")
    db.commit()
    db.refresh(user)
    return _serialize_manager(db, user)


@router.put("/{manager_user_id}/permissions")
def update_manager_permissions(
    manager_user_id: int,
    payload: PermissionUpdateRequest,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    user = db.query(User).filter(User.id == manager_user_id, User.role == "MANAGER").first()
    if not user:
        raise HTTPException(status_code=404, detail="Manager not found")

    all_perms = {p.code: p for p in db.query(Permission).all()}
    desired = {code for code in payload.permissions if code in all_perms}
    existing = {
        up.permission_id: up
        for up in db.query(UserPermission).filter(UserPermission.user_id == user.id).all()
    }

    for code, perm in all_perms.items():
        should_grant = code in desired
        up = existing.get(perm.id)
        was_granted = bool(up and up.granted)
        if up:
            up.granted = should_grant
            up.scope = payload.scope
            up.granted_by_id = admin.id
        elif should_grant:
            db.add(UserPermission(
                user_id=user.id, permission_id=perm.id, granted=True,
                scope=payload.scope, granted_by_id=admin.id,
            ))
        if should_grant != was_granted:
            db.add(PermissionHistory(
                user_id=user.id,
                permission_code=code,
                action="GRANTED" if should_grant else "REVOKED",
                scope=payload.scope,
                changed_by_id=admin.id,
                notes=payload.notes,
            ))

    log_audit(
        db, "UPDATE_PERMISSIONS", "User", str(user.id), admin.id, admin.email,
        f"Set {len(desired)} permissions for {user.email}",
    )
    db.commit()
    return _serialize_manager(db, user)


@router.get("/{manager_user_id}/permissions/history")
def manager_permission_history(manager_user_id: int, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    rows = (
        db.query(PermissionHistory)
        .filter(PermissionHistory.user_id == manager_user_id)
        .order_by(PermissionHistory.created_at.desc())
        .limit(100)
        .all()
    )
    user_map = {u.id: u.full_name for u in db.query(User).all()}
    return [
        {
            "id": r.id,
            "permission_code": r.permission_code,
            "action": r.action,
            "scope": r.scope,
            "changed_by_name": user_map.get(r.changed_by_id),
            "notes": r.notes,
            "created_at": r.created_at.isoformat() if r.created_at else None,
        }
        for r in rows
    ]


@router.post("/{manager_user_id}/reset-password")
def reset_manager_password(
    manager_user_id: int,
    payload: ResetPasswordRequest,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    user = db.query(User).filter(User.id == manager_user_id, User.role == "MANAGER").first()
    if not user:
        raise HTTPException(status_code=404, detail="Manager not found")
    user.password_hash = hash_password(payload.new_password)
    user.failed_login_attempts = 0
    user.locked_until = None
    user.must_change_password = True
    user.temp_password_expires_at = utc_now() + timedelta(hours=24)
    log_audit(db, "ISSUE_TEMP_PASSWORD", "User", str(user.id), admin.id, admin.email, f"Issued 24h temporary password for {user.email}")
    db.commit()
    return {"message": f"Temporary password issued for {user.email} (valid for 24 hours; Manager must change on login)."}
