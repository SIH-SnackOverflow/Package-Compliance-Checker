"""
SQLAlchemy ORM models.

- User: inspectors/enforcement officials with role-based access.
- Scan: one scanned product image + the compliance verdict produced for it.
- DeclarationResult: per-rule outcome for a scan (what the rule engine found).
"""
import enum
import uuid
from datetime import datetime, timezone

from sqlalchemy import (
    Column, String, DateTime, Float, Boolean, Integer, ForeignKey, Text, Enum as SAEnum
)
from sqlalchemy.orm import relationship

from app.core.database import Base


def _uuid() -> str:
    return uuid.uuid4().hex


def _now() -> datetime:
    return datetime.now(timezone.utc)


class UserRole(str, enum.Enum):
    ADMIN = "admin"
    INSPECTOR = "inspector"
    VIEWER = "viewer"


class User(Base):
    __tablename__ = "users"

    id = Column(String, primary_key=True, default=_uuid)
    username = Column(String, unique=True, index=True, nullable=False)
    full_name = Column(String, nullable=True)
    hashed_password = Column(String, nullable=False)
    role = Column(SAEnum(UserRole), default=UserRole.INSPECTOR, nullable=False)
    is_active = Column(Boolean, default=True)
    created_at = Column(DateTime, default=_now)

    scans = relationship("Scan", back_populates="created_by_user")


class ScanStatus(str, enum.Enum):
    COMPLIANT = "compliant"
    NON_COMPLIANT = "non_compliant"
    NEEDS_REVIEW = "needs_review"


class Scan(Base):
    __tablename__ = "scans"

    id = Column(String, primary_key=True, default=_uuid)
    product_name = Column(String, nullable=True)
    image_filename = Column(String, nullable=False)
    image_path = Column(String, nullable=False)

    raw_ocr_text = Column(Text, nullable=True)
    ocr_confidence = Column(Float, nullable=True)

    status = Column(SAEnum(ScanStatus), default=ScanStatus.NEEDS_REVIEW, nullable=False)
    compliance_score = Column(Float, default=0.0)  # 0-100, weighted rule pass rate

    # Snapshot of the engine's original verdict, captured the first time an
    # inspector corrects any declaration on this scan (see app/api/scans.py).
    # `status`/`compliance_score` above are then kept live as the *current*
    # (post-correction) verdict, while these two preserve what the model/OCR
    # engine originally produced — so the UI can show "originally X, corrected
    # to Y" without re-deriving it from the corrections audit trail.
    original_compliance_score = Column(Float, nullable=True)
    original_status = Column(SAEnum(ScanStatus), nullable=True)

    ruleset_version = Column(String, nullable=True)
    report_path = Column(String, nullable=True)  # generated PDF, if exported
    notice_path = Column(String, nullable=True)  # generated Notice of Contravention PDF, if exported

    commodity_type = Column(String, nullable=True)  # id into legal_metrology_rules.yaml commodity_types

    # Opaque token for the public (no-login) verification page/QR code —
    # deliberately separate from `id` so a scan's public-facing identity can
    # be revoked/rotated independently of its internal id if ever needed.
    verification_token = Column(String, unique=True, index=True, nullable=True)

    batch_id = Column(String, index=True, nullable=True)  # groups scans submitted via /api/scans/batch

    created_by = Column(String, ForeignKey("users.id"), nullable=True)
    created_at = Column(DateTime, default=_now)

    created_by_user = relationship("User", back_populates="scans")
    declaration_results = relationship(
        "DeclarationResult", back_populates="scan", cascade="all, delete-orphan"
    )
    corrections = relationship(
        "Correction", back_populates="scan", cascade="all, delete-orphan"
    )


class DeclarationResult(Base):
    __tablename__ = "declaration_results"

    id = Column(Integer, primary_key=True, autoincrement=True)
    scan_id = Column(String, ForeignKey("scans.id"), nullable=False)

    rule_id = Column(String, nullable=False)
    rule_label = Column(String, nullable=False)
    category = Column(String, nullable=True)  # e.g. "mandatory_declaration", "readability"
    passed = Column(Boolean, nullable=False)
    severity = Column(String, default="major")  # major | minor
    matched_text = Column(Text, nullable=True)
    detail = Column(Text, nullable=True)

    # Overlay geometry: bbox_* (0-1 image-fraction) from the OCR engine's
    # real word coordinates; approx_location (a 3x3 grid zone name) from the
    # vision engine, which doesn't return pixel coordinates. At most one set
    # is populated depending on which engine produced this scan.
    bbox_left = Column(Float, nullable=True)
    bbox_top = Column(Float, nullable=True)
    bbox_width = Column(Float, nullable=True)
    bbox_height = Column(Float, nullable=True)
    approx_location = Column(String, nullable=True)

    # True once an inspector has overridden this row's passed/matched_text
    # via the correction feedback loop (see Correction below) — lets the
    # frontend show a "corrected by inspector" badge distinct from the
    # engine's original read.
    corrected = Column(Boolean, default=False)

    scan = relationship("Scan", back_populates="declaration_results")


class Correction(Base):
    """
    One inspector's override of a single declaration result on a scan.

    Kept as an append-only audit row (never edited/deleted) so it doubles as
    training data: original_* preserves exactly what the model/OCR engine
    produced, corrected_* is the human's verdict. Exported via
    /api/scans/export-corrections.jsonl to build a labeled dataset from real
    packaging photos over time, per the team's stated dataset-building
    strategy — the DeclarationResult row itself is also mutated in place
    (see app/api/scans.py) so the live checklist reflects the correction
    immediately, but this table is what survives as the paired
    model-output/human-label record.
    """
    __tablename__ = "corrections"

    id = Column(Integer, primary_key=True, autoincrement=True)
    scan_id = Column(String, ForeignKey("scans.id"), nullable=False, index=True)

    rule_id = Column(String, nullable=False)
    rule_label = Column(String, nullable=False)

    original_passed = Column(Boolean, nullable=False)
    corrected_passed = Column(Boolean, nullable=False)
    original_matched_text = Column(Text, nullable=True)
    corrected_matched_text = Column(Text, nullable=True)
    note = Column(Text, nullable=True)

    corrected_by = Column(String, ForeignKey("users.id"), nullable=True)
    created_at = Column(DateTime, default=_now)

    scan = relationship("Scan", back_populates="corrections")
    corrected_by_user = relationship("User")

    @property
    def corrected_by_username(self) -> str | None:
        return self.corrected_by_user.username if self.corrected_by_user else None


class CaseStatus(str, enum.Enum):
    OPEN = "open"
    NOTICE_ISSUED = "notice_issued"
    UNDER_REVIEW = "under_review"
    RESOLVED = "resolved"
    APPEALED = "appealed"
    DISMISSED = "dismissed"


class Case(Base):
    """
    An enforcement case tracks one scan's violation from detection through
    to resolution — status/assignment changes are logged as CaseEvent rows
    below, so a case shows a full audit trail rather than just current state.
    """
    __tablename__ = "cases"

    id = Column(String, primary_key=True, default=_uuid)
    scan_id = Column(String, ForeignKey("scans.id"), nullable=False, index=True)
    title = Column(String, nullable=True)  # denormalized product name/filename at creation time
    status = Column(SAEnum(CaseStatus), default=CaseStatus.OPEN, nullable=False)

    assigned_to = Column(String, ForeignKey("users.id"), nullable=True)
    created_by = Column(String, ForeignKey("users.id"), nullable=True)
    due_date = Column(DateTime, nullable=True)

    created_at = Column(DateTime, default=_now)
    updated_at = Column(DateTime, default=_now, onupdate=_now)

    scan = relationship("Scan")
    assigned_to_user = relationship("User", foreign_keys=[assigned_to])
    created_by_user = relationship("User", foreign_keys=[created_by])
    events = relationship(
        "CaseEvent", back_populates="case", cascade="all, delete-orphan",
        order_by="CaseEvent.created_at",
    )

    @property
    def assigned_to_username(self) -> str | None:
        return self.assigned_to_user.username if self.assigned_to_user else None

    @property
    def created_by_username(self) -> str | None:
        return self.created_by_user.username if self.created_by_user else None

    @property
    def scan_product_name(self) -> str | None:
        return (self.scan.product_name or self.scan.image_filename) if self.scan else None

    @property
    def scan_status(self) -> "ScanStatus | None":
        return self.scan.status if self.scan else None

    @property
    def scan_compliance_score(self) -> float | None:
        return self.scan.compliance_score if self.scan else None


class CaseEvent(Base):
    __tablename__ = "case_events"

    id = Column(Integer, primary_key=True, autoincrement=True)
    case_id = Column(String, ForeignKey("cases.id"), nullable=False, index=True)

    event_type = Column(String, nullable=False)  # created | status_changed | assigned | note
    from_status = Column(String, nullable=True)
    to_status = Column(String, nullable=True)
    note = Column(Text, nullable=True)

    actor_id = Column(String, ForeignKey("users.id"), nullable=True)
    created_at = Column(DateTime, default=_now)

    case = relationship("Case", back_populates="events")
    actor = relationship("User")

    @property
    def actor_username(self) -> str | None:
        return self.actor.username if self.actor else None
