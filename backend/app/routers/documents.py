import uuid
from datetime import date, datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile
from fastapi.responses import FileResponse
from pydantic import BaseModel
from sqlalchemy import or_
from sqlalchemy.orm import Session

from app.config import get_settings
from app.database import get_db
from app.dependencies import (
    get_current_user, get_scoped_employee_ids, has_permission, require_admin,
)
from app.models.auth import User
from app.models.lifecycle import Document, DocumentActivityLog, DocumentCategory, DocumentVersion
from app.models.organization import Department, Employee
from app.models.workforce import WorkforceCategory, WorkforceWorker
from app.security import utc_now
from app.services.audit import log_audit

router = APIRouter(prefix="/api/documents", tags=["Employee & Workforce Documents"])

IST = ZoneInfo("Asia/Kolkata")
ALLOWED_DOC_EXTS = {".pdf", ".doc", ".docx", ".xls", ".xlsx", ".jpg", ".jpeg", ".png", ".webp"}
MAX_DOC_BYTES = 15 * 1024 * 1024  # 15 MB


def _ist_today() -> date:
    return datetime.now(IST).date()


def _expiry_status(expiry: date | None, today: date) -> str:
    if not expiry:
        return "NO_EXPIRY"
    if expiry < today:
        return "EXPIRED"
    if (expiry - today).days <= 30:
        return "EXPIRING_SOON"
    return "VALID"


def _doc_dir() -> Path:
    d = get_settings().upload_path / "employee_documents"
    d.mkdir(parents=True, exist_ok=True)
    return d


def _log_doc(db: Session, doc_id: int | None, user: User, action: str, details: str | None = None) -> None:
    db.add(DocumentActivityLog(
        document_id=doc_id, actor_user_id=user.id, actor_role=user.role,
        action=action, details=details,
    ))


def _can_access_doc(db: Session, user: User, doc: Document) -> bool:
    if user.role == "ADMIN":
        return True
    if doc.workforce_worker_id is not None:
        return False  # Non-department workforce documents are strictly Admin-only
    if doc.confidentiality == "HIGHLY_CONFIDENTIAL" and not has_permission(db, user, "documents.view_confidential"):
        return False
    if not (has_permission(db, user, "documents.view") or has_permission(db, user, "employees.documents")):
        return False
    if doc.employee_id is None:
        return False
    return doc.employee_id in get_scoped_employee_ids(db, user)


def _serialize_doc(
    d: Document,
    emp_map: dict[int, Employee],
    worker_map: dict[int, WorkforceWorker],
    user_map: dict[int, str],
    dept_map: dict[int, str],
    wf_cat_map: dict[int, str],
    today: date,
) -> dict:
    if d.employee_id and d.employee_id in emp_map:
        e = emp_map[d.employee_id]
        owner_type = "EMPLOYEE"
        owner_code = e.employee_id
        owner_name = e.full_name
        owner_group = dept_map.get(e.department_id, "Unassigned")
    elif d.workforce_worker_id and d.workforce_worker_id in worker_map:
        w = worker_map[d.workforce_worker_id]
        owner_type = "WORKFORCE"
        owner_code = w.worker_id
        owner_name = w.full_name
        owner_group = wf_cat_map.get(w.category_id, "Support Workforce")
    else:
        owner_type = "COMPANY"
        owner_code = "RAJEVO"
        owner_name = "Company"
        owner_group = "Company"

    return {
        "id": d.id,
        "document_code": f"DOC-{d.id:04d}",
        "owner_type": owner_type,
        "employee_id": d.employee_id,
        "workforce_worker_id": d.workforce_worker_id,
        "owner_code": owner_code,
        "owner_name": owner_name,
        "owner_group": owner_group,
        "category": d.category,
        "document_type": d.document_type,
        "title": d.title or d.original_filename,
        "description": d.description,
        "reference_number": d.reference_number,
        "confidentiality": d.confidentiality,
        "issue_date": d.issue_date.isoformat() if d.issue_date else None,
        "expiry_date": d.expiry_date.isoformat() if d.expiry_date else None,
        "expiry_status": _expiry_status(d.expiry_date, today),
        "verification_status": d.verification_status,
        "verification_note": d.verification_note,
        "verified_by_name": user_map.get(d.verified_by_id),
        "verified_at": d.verified_at.isoformat() if d.verified_at else None,
        "version_number": d.version_number,
        "is_archived": d.is_archived,
        "original_filename": d.original_filename,
        "content_type": d.content_type,
        "size_bytes": d.size_bytes,
        "uploaded_by_name": user_map.get(d.uploaded_by_id, "Admin"),
        "created_at": d.created_at.isoformat() if d.created_at else None,
        "updated_at": d.updated_at.isoformat() if d.updated_at else None,
    }


# ---------------------------------------------------------------------------
# Dashboard & Categories
# ---------------------------------------------------------------------------

@router.get("/dashboard")
def documents_dashboard(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    rows = db.query(Document).all()
    if user.role == "MANAGER":
        rows = [d for d in rows if _can_access_doc(db, user, d)]
    today = _ist_today()
    active = [d for d in rows if not d.is_archived]
    return {
        "total": len(active),
        "verified": sum(1 for d in active if d.verification_status == "VERIFIED"),
        "pending_verification": sum(1 for d in active if d.verification_status == "PENDING_REVIEW"),
        "rejected": sum(1 for d in active if d.verification_status == "REJECTED"),
        "expiring_soon": sum(1 for d in active if _expiry_status(d.expiry_date, today) == "EXPIRING_SOON"),
        "expired": sum(1 for d in active if _expiry_status(d.expiry_date, today) == "EXPIRED"),
        "archived": sum(1 for d in rows if d.is_archived),
    }


@router.get("/categories")
def list_doc_categories(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    rows = db.query(DocumentCategory).order_by(DocumentCategory.name.asc()).all()
    return [
        {
            "id": c.id, "code": c.code, "name": c.name, "description": c.description,
            "default_confidentiality": c.default_confidentiality, "is_active": c.is_active,
        }
        for c in rows
    ]


class DocCategoryPayload(BaseModel):
    code: str
    name: str
    description: str | None = None
    default_confidentiality: str = "RESTRICTED"
    is_active: bool = True


@router.post("/categories", status_code=201)
def create_doc_category(payload: DocCategoryPayload, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    code = payload.code.strip().upper().replace(" ", "_")
    name = payload.name.strip()
    if db.query(DocumentCategory).filter(or_(DocumentCategory.code == code, DocumentCategory.name == name)).first():
        raise HTTPException(status_code=400, detail="Document category code or name already exists")
    c = DocumentCategory(
        code=code, name=name, description=payload.description,
        default_confidentiality=payload.default_confidentiality.upper(),
        is_active=payload.is_active,
    )
    db.add(c)
    db.commit()
    db.refresh(c)
    return {"id": c.id, "code": c.code, "name": c.name}


@router.put("/categories/{cat_id}")
def update_doc_category(cat_id: int, payload: DocCategoryPayload, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    c = db.query(DocumentCategory).filter(DocumentCategory.id == cat_id).first()
    if not c:
        raise HTTPException(status_code=404, detail="Document category not found")
    c.code = payload.code.strip().upper().replace(" ", "_")
    c.name = payload.name.strip()
    c.description = payload.description
    c.default_confidentiality = payload.default_confidentiality.upper()
    c.is_active = payload.is_active
    db.commit()
    return {"message": "Document category updated"}


# ---------------------------------------------------------------------------
# List & Upload
# ---------------------------------------------------------------------------

@router.get("")
def list_documents(
    owner_type: str = Query(default="ALL"),  # ALL, EMPLOYEE, WORKFORCE
    employee_id: int | None = Query(default=None),
    workforce_worker_id: int | None = Query(default=None),
    category: str | None = Query(default=None),
    verification_status: str | None = Query(default=None),
    expiry_status: str | None = Query(default=None),
    include_archived: bool = Query(default=False),
    search: str = Query(default=""),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    q = db.query(Document)
    if not include_archived:
        q = q.filter(Document.is_archived == False)
    elif user.role != "ADMIN":
        q = q.filter(Document.is_archived == False)

    if employee_id is not None:
        q = q.filter(Document.employee_id == employee_id)
    if workforce_worker_id is not None:
        if user.role != "ADMIN":
            raise HTTPException(status_code=403, detail="Workforce documents are Admin-only")
        q = q.filter(Document.workforce_worker_id == workforce_worker_id)
    if category:
        q = q.filter(Document.category == category.upper())
    if verification_status:
        q = q.filter(Document.verification_status == verification_status.upper())

    rows = q.order_by(Document.created_at.desc(), Document.id.desc()).all()
    if user.role == "MANAGER":
        rows = [d for d in rows if _can_access_doc(db, user, d)]

    emp_map = {e.id: e for e in db.query(Employee).all()}
    worker_map = {w.id: w for w in db.query(WorkforceWorker).all()} if user.role == "ADMIN" else {}
    user_map = {u.id: u.full_name for u in db.query(User).all()}
    dept_map = {d.id: d.name for d in db.query(Department).all()}
    wf_cat_map = {c.id: c.name for c in db.query(WorkforceCategory).all()} if user.role == "ADMIN" else {}
    today = _ist_today()

    out = []
    term = search.strip().lower()
    for d in rows:
        item = _serialize_doc(d, emp_map, worker_map, user_map, dept_map, wf_cat_map, today)
        if owner_type != "ALL" and item["owner_type"] != owner_type.upper():
            continue
        if expiry_status and item["expiry_status"] != expiry_status.upper():
            continue
        if term and term not in f"{item['id']} {item['document_code']} {item['title']} {item['owner_code']} {item['owner_name']} {item['document_type'] or ''} {item['original_filename']}".lower():
            continue
        out.append(item)
    return out


@router.post("/upload", status_code=201)
async def upload_document(
    file: UploadFile = File(...),
    title: str = Form(...),
    category: str = Form("EMPLOYMENT"),
    document_type: str = Form(""),
    description: str = Form(""),
    reference_number: str = Form(""),
    confidentiality: str = Form("RESTRICTED"),
    employee_id: int | None = Form(None),
    workforce_worker_id: int | None = Form(None),
    issue_date: date | None = Form(None),
    expiry_date: date | None = Form(None),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if user.role != "ADMIN":
        if not has_permission(db, user, "documents.upload"):
            raise HTTPException(status_code=403, detail="Permission denied: documents.upload")
        if workforce_worker_id is not None:
            raise HTTPException(status_code=403, detail="Workforce documents are Admin-only")
        if not employee_id or employee_id not in get_scoped_employee_ids(db, user):
            raise HTTPException(status_code=403, detail="Employee is outside your authorized team scope")

    ext = Path(file.filename or "").suffix.lower()
    if ext not in ALLOWED_DOC_EXTS:
        raise HTTPException(status_code=400, detail="Unsupported file type. Allowed: PDF, DOC, DOCX, XLS, XLSX, JPG, JPEG, PNG, WEBP")
    data = await file.read()
    if len(data) == 0:
        raise HTTPException(status_code=400, detail="Uploaded file is empty (0 bytes)")
    if len(data) > MAX_DOC_BYTES:
        raise HTTPException(status_code=400, detail="File exceeds maximum allowed size (15 MB)")

    stored = f"doc_{uuid.uuid4().hex}{ext}"
    file_path = _doc_dir() / stored
    file_path.write_bytes(data)

    try:
        doc = Document(
            employee_id=employee_id,
            workforce_worker_id=workforce_worker_id,
            category=category.strip().upper(),
            document_type=document_type.strip() or None,
            title=title.strip(),
            description=description.strip() or None,
            reference_number=reference_number.strip() or None,
            confidentiality=confidentiality.strip().upper(),
            issue_date=issue_date,
            expiry_date=expiry_date,
            verification_status="PENDING_REVIEW",
            version_number=1,
            original_filename=Path(file.filename or stored).name,
            stored_filename=stored,
            content_type=file.content_type or "application/octet-stream",
            size_bytes=len(data),
            uploaded_by_id=user.id,
        )
        db.add(doc)
        db.flush()
        db.add(DocumentVersion(
            document_id=doc.id,
            version_number=1,
            original_filename=doc.original_filename,
            stored_filename=stored,
            content_type=doc.content_type,
            size_bytes=doc.size_bytes,
            reason="Initial upload",
            uploaded_by_id=user.id,
        ))
        _log_doc(db, doc.id, user, "UPLOADED", f"Uploaded v1: {doc.title}")
        log_audit(db, "UPLOAD_DOCUMENT", "Document", str(doc.id), user.id, user.email, f"{doc.title} ({doc.confidentiality})")
        db.commit()
        db.refresh(doc)
    except Exception:
        if file_path.exists():
            file_path.unlink(missing_ok=True)
        db.rollback()
        raise
    return {"id": doc.id, "version_number": doc.version_number, "title": doc.title}


# ---------------------------------------------------------------------------
# Replace (Versioning), Verify, Archive, Restore, Download & Preview
# ---------------------------------------------------------------------------

@router.post("/{doc_id}/replace")
async def replace_document(
    doc_id: int,
    file: UploadFile = File(...),
    reason: str = Form("Updated version"),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    doc = db.query(Document).filter(Document.id == doc_id).first()
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found")
    if not _can_access_doc(db, user, doc):
        raise HTTPException(status_code=403, detail="Access denied")
    if user.role != "ADMIN" and not has_permission(db, user, "documents.replace"):
        raise HTTPException(status_code=403, detail="Permission denied: documents.replace")

    ext = Path(file.filename or "").suffix.lower()
    if ext not in ALLOWED_DOC_EXTS:
        raise HTTPException(status_code=400, detail="Unsupported file type")
    data = await file.read()
    if len(data) == 0 or len(data) > MAX_DOC_BYTES:
        raise HTTPException(status_code=400, detail="File must be between 1 byte and 15 MB")

    stored = f"doc_{uuid.uuid4().hex}{ext}"
    (_doc_dir() / stored).write_bytes(data)
    new_ver = doc.version_number + 1
    orig = Path(file.filename or stored).name
    ctype = file.content_type or "application/octet-stream"

    db.add(DocumentVersion(
        document_id=doc.id,
        version_number=new_ver,
        original_filename=orig,
        stored_filename=stored,
        content_type=ctype,
        size_bytes=len(data),
        reason=reason,
        uploaded_by_id=user.id,
    ))
    doc.version_number = new_ver
    doc.original_filename = orig
    doc.stored_filename = stored
    doc.content_type = ctype
    doc.size_bytes = len(data)
    doc.verification_status = "PENDING_REVIEW"
    _log_doc(db, doc.id, user, "REPLACED", f"Uploaded v{new_ver}: {reason}")
    log_audit(db, "REPLACE_DOCUMENT", "Document", str(doc.id), user.id, user.email, f"v{new_ver}: {doc.title}")
    db.commit()
    return {"id": doc.id, "version_number": new_ver, "message": f"Replaced with version {new_ver}. Previous version preserved."}


class VerifyPayload(BaseModel):
    status: str  # VERIFIED, REJECTED, PENDING_REVIEW
    note: str | None = None


class DocumentMetadataPayload(BaseModel):
    title: str | None = None
    category: str | None = None
    document_type: str | None = None
    description: str | None = None
    reference_number: str | None = None
    confidentiality: str | None = None
    issue_date: date | None = None
    expiry_date: date | None = None


@router.put("/{doc_id}")
def update_document_metadata(
    doc_id: int,
    payload: DocumentMetadataPayload,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    doc = db.query(Document).filter(Document.id == doc_id).first()
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found")
    if not _can_access_doc(db, user, doc):
        raise HTTPException(status_code=403, detail="Access denied")
    if user.role != "ADMIN" and not has_permission(db, user, "documents.edit_metadata"):
        raise HTTPException(status_code=403, detail="Permission denied: documents.edit_metadata")

    updates = payload.model_dump(exclude_unset=True)
    if user.role != "ADMIN":
        updates.pop("confidentiality", None)
    changed: list[str] = []
    for k, v in updates.items():
        if k in ("category", "confidentiality") and isinstance(v, str):
            v = v.strip().upper()
        if getattr(doc, k, None) != v:
            setattr(doc, k, v)
            changed.append(k)
    if changed:
        _log_doc(db, doc.id, user, "METADATA_EDITED", f"Updated: {', '.join(changed)}")
        log_audit(db, "UPDATE_DOCUMENT_METADATA", "Document", str(doc.id), user.id, user.email, f"Updated: {', '.join(changed)}")
        db.commit()
    return {"message": "Document metadata updated", "id": doc.id}


@router.post("/{doc_id}/verify")
def verify_document(doc_id: int, payload: VerifyPayload, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    if user.role != "ADMIN" and not has_permission(db, user, "documents.verify"):
        raise HTTPException(status_code=403, detail="Permission denied: documents.verify")
    doc = db.query(Document).filter(Document.id == doc_id).first()
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found")
    if not _can_access_doc(db, user, doc):
        raise HTTPException(status_code=403, detail="Access denied")
    st = payload.status.upper()
    if st not in ("VERIFIED", "REJECTED", "PENDING_REVIEW"):
        raise HTTPException(status_code=400, detail="Invalid verification status")
    if st == "REJECTED" and (not payload.note or not payload.note.strip()):
        raise HTTPException(status_code=400, detail="A rejection reason is required")
    doc.verification_status = st
    doc.verification_note = payload.note.strip() if payload.note else None
    doc.verified_by_id = user.id
    doc.verified_at = utc_now()
    _log_doc(db, doc.id, user, st, payload.note or st)
    log_audit(db, f"DOCUMENT_{st}", "Document", str(doc.id), user.id, user.email, doc.title or doc.original_filename)
    db.commit()
    return {"message": f"Document marked as {st}", "verification_status": st}


@router.post("/{doc_id}/archive")
def archive_document(doc_id: int, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    doc = db.query(Document).filter(Document.id == doc_id).first()
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found")
    doc.is_archived = True
    doc.archived_at = utc_now()
    doc.archived_by_id = admin.id
    _log_doc(db, doc.id, admin, "ARCHIVED", doc.title or doc.original_filename)
    db.commit()
    return {"message": "Document archived"}


@router.post("/{doc_id}/restore")
def restore_document(doc_id: int, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    doc = db.query(Document).filter(Document.id == doc_id).first()
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found")
    doc.is_archived = False
    doc.archived_at = None
    doc.archived_by_id = None
    _log_doc(db, doc.id, admin, "RESTORED", doc.title or doc.original_filename)
    db.commit()
    return {"message": "Document restored"}


@router.get("/{doc_id}/versions")
def list_document_versions(doc_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    doc = db.query(Document).filter(Document.id == doc_id).first()
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found")
    if not _can_access_doc(db, user, doc):
        raise HTTPException(status_code=403, detail="Access denied")
    if user.role != "ADMIN" and not has_permission(db, user, "documents.view_history"):
        raise HTTPException(status_code=403, detail="Permission denied: documents.view_history")
    rows = db.query(DocumentVersion).filter(DocumentVersion.document_id == doc.id).order_by(DocumentVersion.version_number.desc()).all()
    user_map = {u.id: u.full_name for u in db.query(User).all()}
    return [
        {
            "id": v.id, "version_number": v.version_number, "original_filename": v.original_filename,
            "size_bytes": v.size_bytes, "reason": v.reason,
            "uploaded_by_name": user_map.get(v.uploaded_by_id, "Admin"),
            "created_at": v.created_at.isoformat() if v.created_at else None,
        }
        for v in rows
    ]


@router.get("/activity")
def list_document_activity(admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    rows = db.query(DocumentActivityLog).order_by(DocumentActivityLog.created_at.desc()).limit(200).all()
    user_map = {u.id: u.full_name for u in db.query(User).all()}
    return [
        {
            "id": r.id, "document_id": r.document_id,
            "actor_name": user_map.get(r.actor_user_id, "System"), "actor_role": r.actor_role,
            "action": r.action, "details": r.details,
            "created_at": r.created_at.isoformat() if r.created_at else None,
        }
        for r in rows
    ]


@router.get("/{doc_id}/download")
def download_document(
    doc_id: int,
    inline: bool = Query(default=False),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    doc = db.query(Document).filter(Document.id == doc_id).first()
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found")
    if not _can_access_doc(db, user, doc):
        raise HTTPException(status_code=403, detail="You are not authorized to download this document")
    if user.role != "ADMIN" and not has_permission(db, user, "documents.download"):
        raise HTTPException(status_code=403, detail="Permission denied: documents.download")
    path = _doc_dir() / Path(doc.stored_filename).name
    if not path.exists():
        raise HTTPException(status_code=404, detail="Document file missing on server")
    _log_doc(db, doc.id, user, "PREVIEWED" if inline else "DOWNLOADED", doc.original_filename)
    db.commit()
    return FileResponse(
        str(path),
        media_type=doc.content_type,
        filename=None if inline else doc.original_filename,
    )
