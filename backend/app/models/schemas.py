"""Pydantic request/response schemas (the API's public contract)."""
from datetime import datetime
from typing import Optional

from pydantic import BaseModel, ConfigDict

from app.models.db_models import UserRole, ScanStatus, CaseStatus


# ---- Auth ----

class UserCreate(BaseModel):
    username: str
    password: str
    full_name: Optional[str] = None
    role: UserRole = UserRole.INSPECTOR


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    username: str
    full_name: Optional[str]
    role: UserRole
    is_active: bool


class Token(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserOut


# ---- Declaration results ----

class DeclarationResultOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    rule_id: str
    rule_label: str
    category: Optional[str]
    passed: bool
    severity: str
    matched_text: Optional[str]
    detail: Optional[str]
    bbox_left: Optional[float] = None
    bbox_top: Optional[float] = None
    bbox_width: Optional[float] = None
    bbox_height: Optional[float] = None
    approx_location: Optional[str] = None
    corrected: bool = False


# ---- Human-correction feedback loop ----

class CorrectionIn(BaseModel):
    passed: bool
    matched_text: Optional[str] = None
    note: Optional[str] = None


class CorrectionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    scan_id: str
    rule_id: str
    rule_label: str
    original_passed: bool
    corrected_passed: bool
    original_matched_text: Optional[str]
    corrected_matched_text: Optional[str]
    note: Optional[str]
    corrected_by_username: Optional[str] = None
    created_at: datetime


# ---- Commodity types (for the Scan upload form) ----

class StandardSizeOut(BaseModel):
    value: float
    unit: str


class CommodityTypeOut(BaseModel):
    id: str
    label: str
    group: str


# ---- Scans ----

class ScanOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    product_name: Optional[str]
    image_filename: str
    status: ScanStatus
    compliance_score: float
    original_compliance_score: Optional[float] = None
    original_status: Optional[ScanStatus] = None
    ruleset_version: Optional[str]
    raw_ocr_text: Optional[str] = None
    ocr_confidence: Optional[float] = None
    commodity_type: Optional[str] = None
    verification_token: Optional[str] = None
    batch_id: Optional[str] = None
    created_at: datetime
    declaration_results: list[DeclarationResultOut] = []


class ScanSummaryOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    product_name: Optional[str]
    image_filename: str
    status: ScanStatus
    compliance_score: float
    batch_id: Optional[str] = None
    created_at: datetime


# ---- Public (no-login) verification ----

class PublicDeclarationOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    rule_label: str
    category: Optional[str]
    passed: bool
    severity: str
    detail: Optional[str]


class PublicVerificationOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    product_name: Optional[str]
    status: ScanStatus
    compliance_score: float
    ruleset_version: Optional[str]
    created_at: datetime
    declaration_results: list[PublicDeclarationOut] = []


# ---- Batch scanning ----

class BatchScanItemOut(BaseModel):
    filename: str
    scan: Optional[ScanOut] = None
    error: Optional[str] = None


class BatchScanOut(BaseModel):
    batch_id: str
    total: int
    succeeded: int
    failed: int
    items: list[BatchScanItemOut]


# ---- Enforcement case management ----

class CaseEventOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    event_type: str
    from_status: Optional[str]
    to_status: Optional[str]
    note: Optional[str]
    actor_username: Optional[str] = None
    created_at: datetime


class CaseCreateIn(BaseModel):
    scan_id: str
    title: Optional[str] = None
    assigned_to: Optional[str] = None
    due_date: Optional[datetime] = None
    note: Optional[str] = None


class CaseUpdateIn(BaseModel):
    status: Optional[CaseStatus] = None
    assigned_to: Optional[str] = None
    due_date: Optional[datetime] = None
    note: Optional[str] = None


class CaseOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    scan_id: str
    title: Optional[str]
    status: CaseStatus
    assigned_to: Optional[str]
    assigned_to_username: Optional[str] = None
    created_by: Optional[str]
    created_by_username: Optional[str] = None
    due_date: Optional[datetime]
    created_at: datetime
    updated_at: datetime
    scan_product_name: Optional[str] = None
    scan_status: Optional[ScanStatus] = None
    scan_compliance_score: Optional[float] = None
    events: list[CaseEventOut] = []


class CaseSummaryOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    scan_id: str
    title: Optional[str]
    status: CaseStatus
    assigned_to_username: Optional[str] = None
    due_date: Optional[datetime]
    created_at: datetime
    updated_at: datetime
    scan_product_name: Optional[str] = None
    scan_status: Optional[ScanStatus] = None
    scan_compliance_score: Optional[float] = None


# ---- Dashboard ----

class DashboardStats(BaseModel):
    total_scans: int
    compliant: int
    non_compliant: int
    needs_review: int
    avg_compliance_score: float
    most_common_violations: list[dict]
    scans_by_day: list[dict]
    trend: dict = {}
