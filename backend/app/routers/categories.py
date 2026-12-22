from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies import require_admin
from app.models.auth import User
from app.models.organization import Department, Employee, EmployeeCategory
from app.services.audit import log_audit

router = APIRouter(prefix="/api/categories", tags=["Employee Categories & Workforce"])


class CategoryPayload(BaseModel):
    code: str
    name: str
    id_prefix: str
    description: str | None = None
    department_id: int | None = None
    is_active: bool = True


@router.get("")
def list_categories(admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    cats = db.query(EmployeeCategory).order_by(EmployeeCategory.name.asc()).all()
    dept_map = {d.id: d.name for d in db.query(Department).all()}
    return [
        {
            "id": c.id,
            "code": c.code,
            "name": c.name,
            "id_prefix": c.id_prefix,
            "description": c.description,
            "department_id": c.department_id,
            "department_name": dept_map.get(c.department_id) if c.department_id else None,
            "is_active": c.is_active,
            "employees_count": db.query(Employee).filter(Employee.category_id == c.id).count(),
            "active_employees_count": db.query(Employee).filter(Employee.category_id == c.id, Employee.is_active == True).count(),
        }
        for c in cats
    ]


@router.post("", status_code=201)
def create_category(payload: CategoryPayload, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    code = payload.code.strip().upper().replace(" ", "_")
    prefix = payload.id_prefix.strip().upper().replace(" ", "").replace("-", "")
    if not code or not prefix:
        raise HTTPException(status_code=400, detail="Category code and ID prefix are required")
    if db.query(EmployeeCategory).filter(
        (EmployeeCategory.code == code) | (EmployeeCategory.name == payload.name.strip()) | (EmployeeCategory.id_prefix == prefix)
    ).first():
        raise HTTPException(status_code=400, detail="A category with this code, name, or ID prefix already exists")
    cat = EmployeeCategory(
        code=code, name=payload.name.strip(), id_prefix=prefix,
        description=payload.description, department_id=payload.department_id, is_active=payload.is_active,
    )
    db.add(cat)
    db.flush()
    log_audit(db, "CREATE_CATEGORY", "EmployeeCategory", str(cat.id), admin.id, admin.email, f"{cat.name} (RAJEVO-{cat.id_prefix}-XXXX)")
    db.commit()
    db.refresh(cat)
    return {"id": cat.id, "code": cat.code, "name": cat.name, "id_prefix": cat.id_prefix}


@router.put("/{category_id}")
def update_category(category_id: int, payload: CategoryPayload, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    cat = db.query(EmployeeCategory).filter(EmployeeCategory.id == category_id).first()
    if not cat:
        raise HTTPException(status_code=404, detail="Employee category not found")
    cat.code = payload.code.strip().upper().replace(" ", "_")
    cat.name = payload.name.strip()
    cat.id_prefix = payload.id_prefix.strip().upper().replace(" ", "").replace("-", "")
    cat.description = payload.description
    cat.department_id = payload.department_id
    cat.is_active = payload.is_active
    log_audit(db, "UPDATE_CATEGORY", "EmployeeCategory", str(cat.id), admin.id, admin.email, cat.name)
    db.commit()
    return {"message": "Category updated"}
