"""
Enforcement case management.

A Case tracks one scan's violation from detection through to resolution —
deliberately a separate record from Scan itself, since a single non-compliant
scan might not warrant enforcement (a quick re-scan fixes it) while another
becomes a multi-week case with a notice, an appeal, and a resolution. Every
status/assignment change is logged as a CaseEvent so a case page shows a full
audit trail, not just current state — mirrors the append-only pattern used
for Correction (see db_models.py).
"""
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session, joinedload

from app.api.deps import get_current_user, require_role
from app.core.database import get_db
from app.models.db_models import Case, CaseEvent, CaseStatus, Scan, User, UserRole
from app.models.schemas import CaseOut, CaseSummaryOut, CaseCreateIn, CaseUpdateIn

router = APIRouter(prefix="/api/cases", tags=["cases"])


def _now() -> datetime:
    return datetime.now(timezone.utc)


@router.post("", response_model=CaseOut)
def create_case(
    payload: CaseCreateIn,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_role(UserRole.ADMIN, UserRole.INSPECTOR)),
):
    scan = db.query(Scan).filter(Scan.id == payload.scan_id).first()
    if not scan:
        raise HTTPException(status_code=404, detail="Scan not found")

    if payload.assigned_to:
        assignee = db.query(User).filter(User.id == payload.assigned_to, User.is_active.is_(True)).first()
        if not assignee:
            raise HTTPException(status_code=400, detail="assigned_to must be an active user id")

    case = Case(
        scan_id=scan.id,
        title=payload.title or scan.product_name or scan.image_filename,
        assigned_to=payload.assigned_to,
        due_date=payload.due_date,
        created_by=current_user.id,
    )
    db.add(case)
    db.flush()  # get case.id for the event rows below

    db.add(CaseEvent(case_id=case.id, event_type="created", to_status=CaseStatus.OPEN.value, actor_id=current_user.id))
    if payload.assigned_to:
        db.add(CaseEvent(case_id=case.id, event_type="assigned", note=payload.assigned_to, actor_id=current_user.id))
    if payload.note:
        db.add(CaseEvent(case_id=case.id, event_type="note", note=payload.note, actor_id=current_user.id))

    db.commit()
    db.refresh(case)
    return case


@router.get("", response_model=list[CaseSummaryOut])
def list_cases(
    status_filter: str | None = None,
    assigned_to: str | None = None,
    limit: int = 100,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    query = db.query(Case).options(joinedload(Case.scan)).order_by(Case.updated_at.desc())
    if status_filter:
        query = query.filter(Case.status == status_filter)
    if assigned_to:
        query = query.filter(Case.assigned_to == assigned_to)
    return query.limit(limit).all()


@router.get("/{case_id}", response_model=CaseOut)
def get_case(case_id: str, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    case = (
        db.query(Case)
        .options(joinedload(Case.scan), joinedload(Case.events))
        .filter(Case.id == case_id)
        .first()
    )
    if not case:
        raise HTTPException(status_code=404, detail="Case not found")
    return case


@router.patch("/{case_id}", response_model=CaseOut)
def update_case(
    case_id: str,
    payload: CaseUpdateIn,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_role(UserRole.ADMIN, UserRole.INSPECTOR)),
):
    case = db.query(Case).filter(Case.id == case_id).first()
    if not case:
        raise HTTPException(status_code=404, detail="Case not found")

    if payload.status is not None and payload.status != case.status:
        db.add(CaseEvent(
            case_id=case.id, event_type="status_changed",
            from_status=case.status.value, to_status=payload.status.value,
            actor_id=current_user.id,
        ))
        case.status = payload.status

    if payload.assigned_to is not None and payload.assigned_to != case.assigned_to:
        if payload.assigned_to:
            assignee = db.query(User).filter(User.id == payload.assigned_to, User.is_active.is_(True)).first()
            if not assignee:
                raise HTTPException(status_code=400, detail="assigned_to must be an active user id")
        db.add(CaseEvent(case_id=case.id, event_type="assigned", note=payload.assigned_to or "(unassigned)", actor_id=current_user.id))
        case.assigned_to = payload.assigned_to or None

    if payload.due_date is not None:
        case.due_date = payload.due_date

    if payload.note:
        db.add(CaseEvent(case_id=case.id, event_type="note", note=payload.note, actor_id=current_user.id))

    case.updated_at = _now()
    db.commit()
    db.refresh(case)
    return case
