from collections import Counter
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.database import get_db
from app.models.db_models import Scan, DeclarationResult, ScanStatus, User
from app.models.schemas import DashboardStats

router = APIRouter(prefix="/api/dashboard", tags=["dashboard"])


def _window_stats(db: Session, start: datetime, end: datetime) -> dict:
    scans = db.query(Scan).filter(Scan.created_at >= start, Scan.created_at < end).all()
    total = len(scans)
    return {
        "total_scans": total,
        "compliant": sum(1 for s in scans if s.status == ScanStatus.COMPLIANT),
        "non_compliant": sum(1 for s in scans if s.status == ScanStatus.NON_COMPLIANT),
        "needs_review": sum(1 for s in scans if s.status == ScanStatus.NEEDS_REVIEW),
        "avg_compliance_score": round(sum(s.compliance_score for s in scans) / total, 1) if total else 0.0,
    }


@router.get("/stats", response_model=DashboardStats)
def get_stats(days: int = 30, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    now = datetime.now(timezone.utc)
    since = now - timedelta(days=days)
    scans = db.query(Scan).filter(Scan.created_at >= since).all()

    total = len(scans)
    compliant = sum(1 for s in scans if s.status == ScanStatus.COMPLIANT)
    non_compliant = sum(1 for s in scans if s.status == ScanStatus.NON_COMPLIANT)
    needs_review = sum(1 for s in scans if s.status == ScanStatus.NEEDS_REVIEW)
    avg_score = round(sum(s.compliance_score for s in scans) / total, 1) if total else 0.0

    # Trend: compare against the immediately preceding window of equal length,
    # so stat cards can show a "+3 vs previous period" style delta.
    prev_start = since - timedelta(days=days)
    prev = _window_stats(db, prev_start, since)
    trend = {
        "total_scans": total - prev["total_scans"],
        "compliant": compliant - prev["compliant"],
        "non_compliant": non_compliant - prev["non_compliant"],
        "needs_review": needs_review - prev["needs_review"],
        "avg_compliance_score": round(avg_score - prev["avg_compliance_score"], 1),
        "has_previous_data": prev["total_scans"] > 0,
    }

    # Most common violations across the window, by rule label.
    failed_results = (
        db.query(DeclarationResult.rule_label)
        .join(Scan, Scan.id == DeclarationResult.scan_id)
        .filter(Scan.created_at >= since, DeclarationResult.passed == False)  # noqa: E712
        .all()
    )
    counter = Counter(r[0] for r in failed_results)
    most_common = [{"label": label, "count": count} for label, count in counter.most_common(8)]

    # Scans per day for a simple trend chart.
    by_day_counter = Counter(s.created_at.date().isoformat() for s in scans)
    scans_by_day = [
        {"date": d, "count": c} for d, c in sorted(by_day_counter.items())
    ]

    return DashboardStats(
        total_scans=total,
        compliant=compliant,
        non_compliant=non_compliant,
        needs_review=needs_review,
        avg_compliance_score=avg_score,
        most_common_violations=most_common,
        scans_by_day=scans_by_day,
        trend=trend,
    )
