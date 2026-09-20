"""
Vision-API compliance engine — powered by Google Gemini.
Extracts label transcription, checks rules, and returns normalized bounding
boxes [ymin, xmin, ymax, xmax] (0..1000) for exact evidence overlay.
"""
import base64
import io
import json

import google.generativeai as genai
from PIL import Image, ImageOps

from app.core.config import settings
from app.services.rule_engine import (
    RuleResult,
    EvaluationReport,
    load_rules,
    score_results,
    active_rules,
)
from app.services.value_checks import apply_value_checks


class VisionEngineError(RuntimeError):
    pass


_client_configured = False


def _ensure_client() -> None:
    global _client_configured
    if not settings.GEMINI_API_KEY:
        raise VisionEngineError(
            "GEMINI_API_KEY is not set. Add it to backend/.env, or set "
            "COMPLIANCE_ENGINE=ocr_rules in backend/.env to use local OCR."
        )
    if not _client_configured:
        genai.configure(api_key=settings.GEMINI_API_KEY)
        _client_configured = True


def _prepare_image_b64(image_path: str) -> tuple[str, str]:
    pil_img = Image.open(image_path)
    pil_img = ImageOps.exif_transpose(pil_img) or pil_img
    pil_img = pil_img.convert("RGB")

    max_dim = settings.VISION_MAX_IMAGE_DIMENSION
    if max(pil_img.size) > max_dim:
        pil_img.thumbnail((max_dim, max_dim), Image.LANCZOS)

    buf = io.BytesIO()
    pil_img.save(buf, format="JPEG", quality=92)
    b64 = base64.standard_b64encode(buf.getvalue()).decode("ascii")
    return b64, "image/jpeg"


def _build_checklist(rules: list[dict]) -> str:
    lines = []
    for rule in rules:
        mandatory = "mandatory" if rule.get("mandatory", True) else "conditional"
        lines.append(
            f"- id: {rule['id']}\n"
            f"  what to check: {rule['label']}\n"
            f"  severity: {rule.get('severity', 'minor')} ({mandatory})\n"
            f"  guidance: {rule.get('hint', '')}"
        )
    return "\n".join(lines)


def _build_response_schema(rule_ids: list[str]) -> dict:
    return {
        "type": "object",
        "properties": {
            "extracted_text": {
                "type": "string",
                "description": "Full text verbatim as visible on the label.",
            },
            "product_name_guess": {
                "type": "string",
                "description": "Product generic/common name if legible, or empty string.",
            },
            "extraction_confidence": {
                "type": "integer",
                "description": "0-100 score of confidence in readability.",
            },
            "is_wholesale_exempt": {
                "type": "boolean",
                "description": "True if marked for industrial/institutional consumers only (Rule 3(b)) or net quantity > 25 kg/L (Rule 3(a)).",
            },
            "is_specialty_exempt": {
                "type": "boolean",
                "description": "True if fast food packed by restaurant/hotel (Rule 26(b)) or scheduled drug under DPCO (Rule 26(c)) or <= 10g/ml (Rule 26(a)).",
            },
            "mrp_sticker_covers_printed_mrp": {
                "type": "boolean",
                "description": "True if an adhesive sticker appears affixed over the original printed MRP (Rule 6(3) & 18(5) violation).",
            },
            "declarations": {
                "type": "array",
                "items": {
                    "type": "object",
                    "properties": {
                        "rule_id": {"type": "string"},
                        "passed": {"type": "boolean"},
                        "matched_text": {"type": "string"},
                        "readable": {"type": "boolean"},
                        "detail": {"type": "string"},
                        "box_2d": {
                            "type": "array",
                            "items": {"type": "integer"},
                            "description": "Normalized coordinates [ymin, xmin, ymax, xmax] in 0..1000 scale.",
                        },
                    },
                    "required": ["rule_id", "passed", "readable", "matched_text", "detail"],
                },
            },
        },
        "required": ["extracted_text", "product_name_guess", "extraction_confidence", "declarations"],
    }


SYSTEM_PROMPT = """You are a rigorous compliance auditor for India's Legal Metrology \
(Packaged Commodities) Rules, 2011. Read only visible text. Do not invent or infer declarations.
For each declaration found, return its normalized 2D bounding box `box_2d` as \
[ymin, xmin, ymax, xmax] on a 0 to 1000 integer scale.
Check specifically if an adhesive price sticker is affixed to alter declarations (Rule 6(3) \
violation) or cover the manufacturer's original printed MRP (Rule 18(5) violation).
Check if package qualifies for statutory exemption under Rule 3 (wholesale >25kg/L, industrial/institutional) \
or Rule 26 (fast food, DPCO drugs, <=10g/ml).
You MUST output valid JSON conforming strictly to the provided response_schema."""


from dataclasses import dataclass, field


@dataclass
class VisionEvaluation:
    raw_text: str
    confidence: float
    product_name_guess: str | None = None
    report: EvaluationReport = field(default_factory=EvaluationReport)


def evaluate_with_vision(image_path: str, commodity_type_id: str | None = None) -> VisionEvaluation:
    _ensure_client()

    rules_config = load_rules()
    rules = active_rules(rules_config, commodity_type_id)
    rules_by_id = {r["id"]: r for r in rules}
    rule_ids = list(rules_by_id.keys())
    checklist = _build_checklist(rules)
    response_schema = _build_response_schema(rule_ids)

    image_b64, mime_type = _prepare_image_b64(image_path)

    model = genai.GenerativeModel(
        model_name=settings.VISION_MODEL,
        system_instruction=SYSTEM_PROMPT,
        generation_config=genai.GenerationConfig(
            response_mime_type="application/json",
            response_schema=response_schema,
            temperature=0.0,
            max_output_tokens=8192,
        ),
    )

    prompt = (
        f"Checklist to evaluate:\n\n{checklist}\n\n"
        f"Assess all {len(rule_ids)} checklist items and return valid JSON."
    )

    try:
        response = model.generate_content(
            contents=[
                {
                    "role": "user",
                    "parts": [
                        {"inline_data": {"mime_type": mime_type, "data": image_b64}},
                        {"text": prompt},
                    ],
                }
            ]
        )
        data = json.loads(response.text.strip())
    except Exception as exc:
        raise VisionEngineError(f"Gemini Vision request failed: {exc}") from exc

    declarations = {d["rule_id"]: d for d in data.get("declarations", [])}
    sticker_overlaid = bool(data.get("mrp_sticker_covers_printed_mrp"))
    is_wholesale_exempt = bool(data.get("is_wholesale_exempt"))
    is_specialty_exempt = bool(data.get("is_specialty_exempt"))

    results: list[RuleResult] = []

    # Rule 3 & Rule 26 Statutory Exemptions Check
    if is_wholesale_exempt:
        results.append(RuleResult(
            rule_id="statutory_exemption_rule3",
            rule_label="Statutory wholesale / institutional exemption (Rule 3)",
            category="mandatory_declaration",
            passed=True,
            severity="minor",
            detail="Package identified as wholesale (>25 kg/L) or industrial/institutional consumer only (exempt under Rule 3).",
        ))
    if is_specialty_exempt:
        results.append(RuleResult(
            rule_id="statutory_exemption_rule26",
            rule_label="Statutory specialty / small package exemption (Rule 26)",
            category="mandatory_declaration",
            passed=True,
            severity="minor",
            detail="Package identified as <=10g/ml, fast food, or DPCO drug formulation (exempt under Rule 26).",
        ))

    for rule_id, rule_def in rules_by_id.items():
        decl = declarations.get(rule_id)
        label = rule_def["label"]
        category = rule_def.get("category", "mandatory_declaration")
        severity = rule_def.get("severity", "minor")
        mandatory = rule_def.get("mandatory", True)

        if decl is None:
            results.append(RuleResult(
                rule_id=rule_id, rule_label=label, category=category,
                passed=False, severity=severity, detail="Not assessed by vision model.",
            ))
            continue

        passed = bool(decl.get("passed"))
        matched_text = decl.get("matched_text") or None
        box = decl.get("box_2d")

        bbox_dict = None
        if box and len(box) == 4:
            ymin, xmin, ymax, xmax = box
            left = max(0.0, min(1.0, xmin / 1000.0))
            top = max(0.0, min(1.0, ymin / 1000.0))
            width = max(0.0, min(1.0, (xmax - xmin) / 1000.0))
            height = max(0.0, min(1.0, (ymax - ymin) / 1000.0))
            bbox_dict = {"left": left, "top": top, "width": width, "height": height}

        if rule_id == "mrp_sticker_tampering":
            passed = not sticker_overlaid
            detail = (
                "MRP alteration/sticker overlay detected (violates Rule 6(3) & Rule 18(5))."
                if sticker_overlaid
                else "No sticker alteration detected over MRP."
            )
        else:
            detail = None if passed else (decl.get("detail") or rule_def.get("hint"))

        results.append(RuleResult(
            rule_id=rule_id,
            rule_label=label,
            category=category,
            passed=passed,
            severity=severity,
            matched_text=matched_text,
            detail=detail,
            bbox=bbox_dict,
        ))

        # Typography / Aspect ratio check (Rule 7(3): exempting 1, I, i, l)
        if passed and bbox_dict and rule_id == "net_quantity":
            box_w = bbox_dict["width"]
            box_h = bbox_dict["height"]
            aspect_ok = (box_w / max(0.0001, box_h)) >= 0.33
            results.append(RuleResult(
                rule_id="numeral_aspect_ratio",
                rule_label="Net quantity numeral aspect ratio (Rule 7(3))",
                category="readability",
                passed=aspect_ok,
                severity="minor",
                matched_text=matched_text,
                detail=None if aspect_ok else "Numeral appears compressed: width is less than 1/3 height (violates Rule 7(3)).",
                bbox=bbox_dict,
            ))

        if mandatory and passed:
            readable = bool(decl.get("readable", True))
            results.append(RuleResult(
                rule_id=f"{rule_id}__readability",
                rule_label=f"{label} — text size/readability",
                category="readability",
                passed=readable,
                severity="minor",
                matched_text=matched_text,
                detail=None if readable else "Flagged as hard to read on packaging.",
                bbox=bbox_dict,
            ))

    results = apply_value_checks(
        results, rules_config, commodity_type_id, full_text=data.get("extracted_text", "")
    )

    confidence = float(data.get("extraction_confidence", 75))
    low_confidence = confidence < 40.0
    compliance_score, status = score_results(results, rules_config, low_confidence)

    report = EvaluationReport(
        results=results,
        compliance_score=compliance_score,
        status=status,
        ruleset_version=rules_config.get("version", "unknown"),
    )

    return VisionEvaluation(
        raw_text=data.get("extracted_text", ""),
        confidence=confidence,
        product_name_guess=data.get("product_name_guess") or None,
        report=report,
    )
