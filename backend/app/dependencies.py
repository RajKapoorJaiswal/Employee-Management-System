from datetime import timezone
from typing import Set
from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import or_
from sqlalchemy.orm import Session

from app.database import get_db
from app.models.auth import AuthSession, Permission, User, UserPermission
from app.models.organization import (
    Department, Employee, ManagerDepartmentAssignment, ManagerProfile, Team, TeamManagerAssignment,
)
from app.security import decode_access_token, utc_now

bearer_scheme = HTTPBearer(auto_error=False)


def _as_utc(dt):
    if dt is None:
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt


def get_current_user(
    request: Request,
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    db: Session = Depends(get_db),
) -> User:
    if not credentials or credentials.scheme.lower() != "bearer":
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required",
        )
    payload = decode_access_token(credentials.credentials)
    if not payload or "sub" not in payload or "jti" not in payload:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired token",
        )

    jti = payload["jti"]
    session = db.query(AuthSession).filter(AuthSession.jti == jti).first()
    if not session or session.revoked_at is not None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Session has been revoked or expired",
        )
    if _as_utc(session.expires_at) < utc_now():
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Session expired",
        )

    user = db.query(User).filter(User.id == int(payload["sub"])).first()
    if not user or not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Account is inactive or unavailable",
        )
    if user.role not in ("ADMIN", "MANAGER"):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only Admin and Manager accounts are permitted.",
        )

    request.state.session_jti = jti
    return user


def require_admin(user: User = Depends(get_current_user)) -> User:
    if user.role != "ADMIN":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Admin access required",
        )
    return user


def get_user_permission_codes(db: Session, user: User) -> Set[str]:
    if user.role == "ADMIN":
        return {"*"}
    rows = (
        db.query(Permission.code)
        .join(UserPermission, UserPermission.permission_id == Permission.id)
        .filter(UserPermission.user_id == user.id, UserPermission.granted == True)
        .all()
    )
    return {r[0] for r in rows}


def has_permission(db: Session, user: User, perm_code: str) -> bool:
    if user.role == "ADMIN":
        return True
    perms = get_user_permission_codes(db, user)
    return perm_code in perms


def require_permission(perm_code: str):
    def _dep(user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> User:
        if user.role == "ADMIN":
            return user
        if not has_permission(db, user, perm_code):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Permission denied: {perm_code}",
            )
        return user
    return _dep


def get_manager_department_ids(db: Session, user: User) -> Set[int]:
    if user.role == "ADMIN":
        return {d.id for d in db.query(Department.id).all()}
    dept_ids: Set[int] = set()
    profile = db.query(ManagerProfile).filter(ManagerProfile.user_id == user.id).first()
    if profile and profile.department_id:
        dept_ids.add(profile.department_id)
    for row in (
        db.query(ManagerDepartmentAssignment.department_id)
        .filter(ManagerDepartmentAssignment.manager_user_id == user.id)
        .all()
    ):
        dept_ids.add(row[0])
    for row in db.query(Department.id).filter(Department.head_manager_id == user.id).all():
        dept_ids.add(row[0])
    for row in (
        db.query(Team.department_id)
        .filter(or_(Team.manager_user_id == user.id, Team.team_leader_user_id == user.id))
        .all()
    ):
        dept_ids.add(row[0])
    for row in (
        db.query(Team.department_id)
        .join(TeamManagerAssignment, TeamManagerAssignment.team_id == Team.id)
        .filter(TeamManagerAssignment.manager_user_id == user.id)
        .all()
    ):
        dept_ids.add(row[0])
    return dept_ids


def get_manager_team_ids(db: Session, user: User) -> Set[int]:
    if user.role == "ADMIN":
        return {t.id for t in db.query(Team.id).all()}
    ids = {
        r[0]
        for r in db.query(Team.id)
        .filter(or_(Team.manager_user_id == user.id, Team.team_leader_user_id == user.id))
        .all()
    }
    for row in (
        db.query(TeamManagerAssignment.team_id)
        .filter(TeamManagerAssignment.manager_user_id == user.id)
        .all()
    ):
        ids.add(row[0])
    return ids


def get_scoped_employee_ids(db: Session, user: User) -> Set[int]:
    """Return IDs of employees visible to this user. Admin sees all; Manager sees strictly assigned."""
    if user.role == "ADMIN":
        return {e.id for e in db.query(Employee.id).all()}
    team_ids = get_manager_team_ids(db, user)
    dept_ids = get_manager_department_ids(db, user)
    conditions = [
        Employee.reporting_manager_id == user.id,
        Employee.team_leader_user_id == user.id,
    ]
    if team_ids:
        conditions.append(Employee.team_id.in_(team_ids))
    if dept_ids:
        # Only include department employees where this user is head_manager of that department
        headed_depts = {
            r[0] for r in db.query(Department.id).filter(Department.head_manager_id == user.id).all()
        }
        if headed_depts:
            conditions.append(Employee.department_id.in_(headed_depts))
    rows = db.query(Employee.id).filter(or_(*conditions)).all()
    return {r[0] for r in rows}


def ensure_employee_in_scope(db: Session, user: User, employee_id: int) -> Employee:
    emp = db.query(Employee).filter(Employee.id == employee_id).first()
    if not emp:
        raise HTTPException(status_code=404, detail="Employee not found")
    if user.role == "ADMIN":
        return emp
    if emp.id not in get_scoped_employee_ids(db, user):
        raise HTTPException(status_code=403, detail="Employee is outside your authorized scope")
    return emp
