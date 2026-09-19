import csv
import io
import json
import shutil
import uuid
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, UploadFile, File, Form
from fastapi.responses import FileResponse, StreamingResponse
from sqlalchemy.orm import Session, joinedload

from app.api.deps import get_current_user, require_role
from app.core.config import settings
from app.core.database import get_db
from app.models.db_models import Scan, DeclarationResult, Correction, User, UserRole
from app.models.schemas import (
    ScanOut, ScanSummaryOut, CommodityTypeOut, BatchScanOut, BatchScanItemOut,
    CorrectionIn, CorrectionOut,
)
from app.services.ocr_service import run_ocr
from app.services.rule_engine import evaluate, EvaluationReport, RuleResult, load_rules, score_results
from app.services.vision_service import evaluate_with_vision, VisionEngineError
from app.services.report_service import generate_pdf_report, generate_notice_pdf

router = APIRouter(prefix="/api/scans", tags=["scans"])

ALLOWED_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp", ".bmp"}
MAX_BATCH_FILES = 20


@router.get("/commodity-types", response_model=list[CommodityTypeOut])
def list_commodity_types(current_user: User = Depends(get_current_user)):
    """Drives the category selector on the Scan upload form — see legal_metrology_rules.yaml."""
    rules_config = load_rules()
    return rules_config.get("commodity_types", [])


def _run_one_scan(
    saved_path: Path, commodity_type_id: str | None, product_name: str | None
) -> tuple[EvaluationReport, str, float, str | None]:
    """Shared by create_scan and the batch endpoint below."""
    if settings.COMPLIANCE_ENGINE == "vision":
        vision_result = evaluate_with_vision(str(saved_path), commodity_type_id)
        evaluation = vision_result.report
        raw_text = vision_result.raw_text
        confidence = vision_result.confidence
        if not product_name and vision_result.product_name_guess:
            product_name = vision_result.product_name_guess
    else:
        ocr_result = run_ocr(str(saved_path))
        evaluation = evaluate(ocr_result, commodity_type_id)
        raw_text = ocr_result.full_text
        confidence = ocr_result.mean_confidence
    return evaluation, raw_text, confidence, product_name


def _save_scan(
    db: Session,
    evaluation: EvaluationReport,
    raw_text: str,
    confidence: float,
    product_name: str | None,
    image_filename: str,
    saved_path: Path,
    commodity_type_id: str | None,
    current_user: User,
    batch_id: str | None = None,
) -> Scan:
    scan = Scan(
        id=uuid.uuid4().hex,
        product_name=product_name,
        image_filename=image_filename,
        image_path=str(saved_path),
        raw_ocr_text=raw_text,
        ocr_confidence=confidence,
        status=evaluation.status,
        compliance_score=evaluation.compliance_score,
        ruleset_version=evaluation.ruleset_version,
        commodity_type=commodity_type_id,
        verification_token=uuid.uuid4().hex,
        batch_id=batch_id,
        created_by=current_user.id,
    )
    db.add(scan)
    db.flush()  # get scan.id available for FK rows below

    for r in evaluation.results:
        db.add(DeclarationResult(
            scan_id=scan.id,
            rule_id=r.rule_id,
            rule_label=r.rule_label,
            category=r.category,
            passed=r.passed,
            severity=r.severity,
            matched_text=r.matched_text,
            detail=r.detail,
            bbox_left=r.bbox["left"] if r.bbox else None,
            bbox_top=r.bbox["top"] if r.bbox else None,
            bbox_width=r.bbox["width"] if r.bbox else None,
            bbox_height=r.bbox["height"] if r.bbox else None,
            approx_location=r.approx_location,
        ))

    db.commit()
    db.refresh(scan)
    return scan


@router.post("", response_model=ScanOut)
def create_scan(
    file: UploadFile = File(...),
    product_name: str | None = Form(default=None),
    commodity_type: str | None = Form(default=None),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    ext = Path(file.filename or "").suffix.lower()
    if ext not in ALLOWED_EXTENSIONS:
        raise HTTPException(status_code=400, detail=f"Unsupported file type '{ext}'. Allowed: {sorted(ALLOWED_EXTENSIONS)}")

    scan_id = uuid.uuid4().hex
    saved_filename = f"{scan_id}{ext}"
    saved_path = settings.UPLOAD_DIR / saved_filename

    with saved_path.open("wb") as buffer:
        shutil.copyfileobj(file.file, buffer)

    try:
        evaluation, raw_text, confidence, product_name = _run_one_scan(saved_path, commodity_type, product_name)
    except VisionEngineError as exc:
        saved_path.unlink(missing_ok=True)
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except Exception as exc:  # pragma: no cover - defensive: bad/corrupt image etc.
        saved_path.unlink(missing_ok=True)
        raise HTTPException(status_code=422, detail=f"Could not process image: {exc}") from exc

    return _save_scan(
        db, evaluation, raw_text, confidence, product_name,
        file.filename, saved_path, commodity_type, current_user,
    )


@router.post("/batch", response_model=BatchScanOut)
def create_batch_scan(
    files: list[UploadFile] = File(...),
    commodity_type: str | None = Form(default=None),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """
    Upload many label photos from one inspection sweep in a single request.
    Each file is scanned independently (one bad/unreadable image doesn't
    abort the rest); results share a batch_id so History can filter to the
    sweep and /api/scans/export.csv?batch_id=... can pull a summary for the
    day's inspection.
    """
    if len(files) > MAX_BATCH_FILES:
        raise HTTPException(status_code=400, detail=f"Batch limited to {MAX_BATCH_FILES} images at a time.")

    batch_id = uuid.uuid4().hex
    items: list[BatchScanItemOut] = []

    for file in files:
        ext = Path(file.filename or "").suffix.lower()
        if ext not in ALLOWED_EXTENSIONS:
            items.append(BatchScanItemOut(filename=file.filename or "?", error=f"Unsupported file type '{ext}'."))
            continue

        scan_id = uuid.uuid4().hex
        saved_path = settings.UPLOAD_DIR / f"{scan_id}{ext}"
        try:
            with saved_path.open("wb") as buffer:
                shutil.copyfileobj(file.file, buffer)
            evaluation, raw_text, confidence, product_name = _run_one_scan(saved_path, commodity_type, None)
            scan = _save_scan(
                db, evaluation, raw_text, confidence, product_name,
                file.filename, saved_path, commodity_type, current_user, batch_id=batch_id,
            )
            items.append(BatchScanItemOut(filename=file.filename or scan.image_filename, scan=scan))
        except VisionEngineError as exc:
            saved_path.unlink(missing_ok=True)
            items.append(BatchScanItemOut(filename=file.filename or "?", error=str(exc)))
        except Exception as exc:  # pragma: no cover - defensive: bad/corrupt image etc.
            saved_path.unlink(missing_ok=True)
            items.append(BatchScanItemOut(filename=file.filename or "?", error=f"Could not process image: {exc}"))

    succeeded = sum(1 for i in items if i.scan is not None)
    return BatchScanOut(
        batch_id=batch_id, total=len(files), succeeded=succeeded, failed=len(files) - succeeded, items=items,
    )


@router.get("", response_model=list[ScanSummaryOut])
def list_scans(
    status_filter: str | None = None,
    batch_id: str | None = None,
    limit: int = 100,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    query = db.query(Scan).order_by(Scan.created_at.desc())
    if status_filter:
        query = query.filter(Scan.status == status_filter)
    if batch_id:
        query = query.filter(Scan.batch_id == batch_id)
    return query.limit(limit).all()


@router.get("/export.csv")
def export_scans_csv(
    status_filter: str | None = None,
    batch_id: str | None = None,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    query = db.query(Scan).order_by(Scan.created_at.desc())
    if status_filter:
        query = query.filter(Scan.status == status_filter)
    if batch_id:
        query = query.filter(Scan.batch_id == batch_id)
    scans = query.all()

    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow([
        "Scan ID", "Product", "Status", "Compliance Score", "Commodity Type",
        "Ruleset Version", "Extraction Confidence", "Scanned At (UTC)", "Batch ID",
    ])
    for s in scans:
        writer.writerow([
            s.id,
            s.product_name or s.image_filename,
            s.status.value if hasattr(s.status, "value") else s.status,
            s.compliance_score,
            s.commodity_type or "",
            s.ruleset_version or "",
            s.ocr_confidence if s.ocr_confidence is not None else "",
            s.created_at.strftime("%Y-%m-%d %H:%M:%S"),
            s.batch_id or "",
        ])
    buf.seek(0)
    return StreamingResponse(
        iter([buf.getvalue()]),
        media_type="text/csv",
        headers={"Content-Disposition": "attachment; filename=compliance-scans.csv"},
    )


@router.get("/export-corrections.jsonl")
def export_corrections_jsonl(db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    """
    Every human correction ever made, one JSON object per line — the paired
    model-output/human-label record the team's dataset-building strategy
    calls for (see Correction's docstring in db_models.py). Each line pairs
    what the engine originally produced with what an inspector corrected it
    to, plus enough scan context (commodity type, engine) to be usable as
    training/eval data on its own without joining back to the live DB.
    """
    corrections = (
        db.query(Correction)
        .options(joinedload(Correction.corrected_by_user), joinedload(Correction.scan))
        .order_by(Correction.created_at.asc())
        .all()
    )

    def _lines():
        for c in corrections:
            yield json.dumps({
                "scan_id": c.scan_id,
                "commodity_type": c.scan.commodity_type if c.scan else None,
                "rule_id": c.rule_id,
                "rule_label": c.rule_label,
                "original_passed": c.original_passed,
                "corrected_passed": c.corrected_passed,
                "original_matched_text": c.original_matched_text,
                "corrected_matched_text": c.corrected_matched_text,
                "note": c.note,
                "corrected_by": c.corrected_by_username,
                "created_at": c.created_at.isoformat() if c.created_at else None,
            }) + "\n"

    return StreamingResponse(
        _lines(),
        media_type="application/x-ndjson",
        headers={"Content-Disposition": "attachment; filename=corrections-dataset.jsonl"},
    )


@router.get("/{scan_id}", response_model=ScanOut)
def get_scan(scan_id: str, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    scan = (
        db.query(Scan)
        .options(joinedload(Scan.declaration_results))
        .filter(Scan.id == scan_id)
        .first()
    )
    if not scan:
        raise HTTPException(status_code=404, detail="Scan not found")
    return scan


@router.get("/{scan_id}/image")
def get_scan_image(scan_id: str, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    scan = db.query(Scan).filter(Scan.id == scan_id).first()
    if not scan or not Path(scan.image_path).exists():
        raise HTTPException(status_code=404, detail="Image not found")
    return FileResponse(scan.image_path)


@router.get("/{scan_id}/corrections", response_model=list[CorrectionOut])
def list_corrections(scan_id: str, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    scan = db.query(Scan).filter(Scan.id == scan_id).first()
    if not scan:
        raise HTTPException(status_code=404, detail="Scan not found")
    return (
        db.query(Correction)
        .options(joinedload(Correction.corrected_by_user))
        .filter(Correction.scan_id == scan_id)
        .order_by(Correction.created_at.asc())
        .all()
    )


@router.patch("/{scan_id}/declarations/{rule_id}/correct", response_model=ScanOut)
def correct_declaration(
    scan_id: str,
    rule_id: str,
    payload: CorrectionIn,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_role(UserRole.ADMIN, UserRole.INSPECTOR)),
):
    """
    An inspector overrides a single declaration's automated verdict (the
    engine misread the label, or was too strict/lenient). Records an
    append-only Correction audit row (see its docstring — this is also the
    labeled-dataset export), mutates the live DeclarationResult so the
    checklist reflects it immediately, then recomputes the scan's overall
    compliance_score/status from the corrected set of results so the verdict
    stays consistent with what's on screen. The scan's very first correction
    snapshots the engine's original score/status onto the scan (kept
    thereafter) so the UI can show "originally X — corrected to Y".
    """
    scan = (
        db.query(Scan)
        .options(joinedload(Scan.declaration_results))
        .filter(Scan.id == scan_id)
        .first()
    )
    if not scan:
        raise HTTPException(status_code=404, detail="Scan not found")

    row = next((r for r in scan.declaration_results if r.rule_id == rule_id), None)
    if row is None:
        raise HTTPException(status_code=404, detail=f"No declaration result with rule_id '{rule_id}' on this scan")

    if scan.original_compliance_score is None:
        scan.original_compliance_score = scan.compliance_score
        scan.original_status = scan.status

    db.add(Correction(
        scan_id=scan.id,
        rule_id=row.rule_id,
        rule_label=row.rule_label,
        original_passed=row.passed,
        corrected_passed=payload.passed,
        original_matched_text=row.matched_text,
        corrected_matched_text=payload.matched_text,
        note=payload.note,
        corrected_by=current_user.id,
    ))

    row.passed = payload.passed
    if payload.matched_text is not None:
        row.matched_text = payload.matched_text
    row.corrected = True
    if payload.passed:
        row.detail = None

    rules_config = load_rules()
    results = [
        RuleResult(
            rule_id=r.rule_id, rule_label=r.rule_label, category=r.category,
            passed=r.passed, severity=r.severity, matched_text=r.matched_text, detail=r.detail,
        )
        for r in scan.declaration_results
    ]
    # A human has now verified this declaration directly, so the low-OCR-
    # confidence gate that forces NEEDS_REVIEW no longer applies here — that
    # gate exists for un-reviewed automated reads, not corrected ones.
    compliance_score, status = score_results(results, rules_config, low_confidence=False)
    scan.compliance_score = compliance_score
    scan.status = status

    db.commit()
    db.refresh(scan)
    return scan


@router.post("/{scan_id}/report")
def create_report(scan_id: str, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    scan = (
        db.query(Scan)
        .options(joinedload(Scan.declaration_results))
        .filter(Scan.id == scan_id)
        .first()
    )
    if not scan:
        raise HTTPException(status_code=404, detail="Scan not found")
    report_path = generate_pdf_report(scan)
    scan.report_path = report_path
    db.commit()
    return FileResponse(report_path, filename=f"compliance-report-{scan_id}.pdf", media_type="application/pdf")


@router.post("/{scan_id}/notice")
def create_notice(scan_id: str, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    scan = (
        db.query(Scan)
        .options(joinedload(Scan.declaration_results))
        .filter(Scan.id == scan_id)
        .first()
    )
    if not scan:
        raise HTTPException(status_code=404, detail="Scan not found")
    rules_config = load_rules()
    notice_path = generate_notice_pdf(scan, rules_config)
    scan.notice_path = notice_path
    db.commit()
    return FileResponse(notice_path, filename=f"notice-of-contravention-{scan_id}.pdf", media_type="application/pdf")


@router.delete("/{scan_id}", status_code=204)
def delete_scan(
    scan_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_role(UserRole.ADMIN, UserRole.INSPECTOR)),
):
    scan = db.query(Scan).filter(Scan.id == scan_id).first()
    if not scan:
        raise HTTPException(status_code=404, detail="Scan not found")
    Path(scan.image_path).unlink(missing_ok=True)
    if scan.report_path:
        Path(scan.report_path).unlink(missing_ok=True)
    if scan.notice_path:
        Path(scan.notice_path).unlink(missing_ok=True)
    db.delete(scan)
    db.commit()
    return None
