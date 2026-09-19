"""
Public, no-login endpoints — the "scan the QR code" consumer-facing surface.

Deliberately minimal: returns only what's safe to show a stranger who
scanned a code (verdict, score, checklist labels + pass/fail + explanation —
no raw OCR dump, no internal scan id, no inspector/uploader identity).
Anyone holding the token can view it; tokens are per-scan random uuid4s,
never sequential or derived from the scan id, so this can't be used to
enumerate or browse the scan history.
"""
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session, joinedload

from app.core.database import get_db
from app.models.db_models import Scan
from app.models.schemas import PublicVerificationOut
from app.services.qr_service import get_or_create_qr

router = APIRouter(prefix="/api/public", tags=["public"])


def _get_by_token(token: str, db: Session) -> Scan:
    scan = (
        db.query(Scan)
        .options(joinedload(Scan.declaration_results))
        .filter(Scan.verification_token == token)
        .first()
    )
    if not scan:
        raise HTTPException(status_code=404, detail="Verification code not found or has expired.")
    return scan


@router.get("/verify/{token}", response_model=PublicVerificationOut)
def verify(token: str, db: Session = Depends(get_db)):
    return _get_by_token(token, db)


@router.get("/verify/{token}/image")
def verify_image(token: str, db: Session = Depends(get_db)):
    scan = _get_by_token(token, db)
    if not Path(scan.image_path).exists():
        raise HTTPException(status_code=404, detail="Image not found")
    return FileResponse(scan.image_path)


@router.get("/verify/{token}/qr.png")
def verify_qr(token: str, db: Session = Depends(get_db)):
    _get_by_token(token, db)  # 404s early if the token is unknown, before generating anything
    return FileResponse(get_or_create_qr(token), media_type="image/png")
