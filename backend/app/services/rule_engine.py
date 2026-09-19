"""
Configurable rule engine.

Loads app/rules/legal_metrology_rules.yaml (hot-reloaded on every scan —
no restart needed while tuning rules) and evaluates a label's OCR output
against it. Also runs a readability check: for every mandatory declaration
that *did* match, estimate whether the matched text is large enough on the
package to plausibly be read, using OCR word bounding-box height as a
fraction of the image height as a stand-in for physical font size (a true
mm measurement would need a calibration reference in the photo, which is a
natural v2 extension noted in the README).
"""
import re
from dataclasses import dataclass, field
from functools import lru_cache

import yaml

from app.core.config import settings
from app.models.db_models import ScanStatus
from app.services.ocr_service import OcrResult, OcrWord

# Fallback defaults, used only if a `scoring:` section is missing from the
# rules YAML (e.g. an older ruleset file). Normally these are read live from
# rules_config["scoring"] every scan — see _scoring_config() — so tuning
# severity weights or the compliant threshold is a YAML edit, not a code
# change or redeploy.
_DEFAULT_SEVERITY_WEIGHTS = {"major": 3.0, "minor": 1.0}
_DEFAULT_CONDITIONAL_WEIGHT = 0.5
_DEFAULT_READABILITY_WEIGHT = 1.0
_DEFAULT_VALUE_VALIDATION_WEIGHT = 1.0
_DEFAULT_SAFETY_ALERT_WEIGHT = 2.0
_DEFAULT_COMPLIANT_SCORE_THRESHOLD = 85.0


def _scoring_config(rules_config: dict) -> dict:
    scoring = rules_config.get("scoring") or {}
    return {
        "severity_weights": {**_DEFAULT_SEVERITY_WEIGHTS, **scoring.get("severity_weights", {})},
        "conditional_weight": scoring.get("conditional_weight", _DEFAULT_CONDITIONAL_WEIGHT),
        "readability_weight": scoring.get("readability_weight", _DEFAULT_READABILITY_WEIGHT),
        "value_validation_weight": scoring.get("value_validation_weight", _DEFAULT_VALUE_VALIDATION_WEIGHT),
        "safety_alert_weight": scoring.get("safety_alert_weight", _DEFAULT_SAFETY_ALERT_WEIGHT),
        "compliant_threshold": scoring.get("compliant_threshold", _DEFAULT_COMPLIANT_SCORE_THRESHOLD),
    }


def get_commodity_type(rules_config: dict, commodity_type_id: str | None) -> dict | None:
    if not commodity_type_id:
        return None
    for ct in rules_config.get("commodity_types", []):
        if ct["id"] == commodity_type_id:
            return ct
    return None


def active_rules(rules_config: dict, commodity_type_id: str | None) -> list[dict]:
    """
    Rules scoped with `applies_to: [group, ...]` are only active when the
    selected commodity type belongs to one of those groups (e.g. the FSSAI
    license rule only applies to group: food). Rules with no `applies_to`
    apply to every commodity type, including when none is selected.
    """
    commodity_type = get_commodity_type(rules_config, commodity_type_id)
    group = commodity_type.get("group") if commodity_type else None
    out = []
    for rule in rules_config.get("rules", []):
        scope = rule.get("applies_to")
        if not scope or group in scope:
            out.append(rule)
    return out


@dataclass
class RuleResult:
    rule_id: str
    rule_label: str
    category: str
    passed: bool
    severity: str
    matched_text: str | None = None
    detail: str | None = None
    # Precise pixel-fraction box (OCR engine only — computed from real word
    # coordinates). Each value is 0-1, a fraction of image width/height, so
    # the frontend can position it without knowing the original image size.
    bbox: dict | None = None  # {"left":, "top":, "width":, "height":} in [0,1]
    # Coarse 3x3 grid zone (vision engine only — Claude doesn't return pixel
    # coordinates, but can estimate roughly where on the label something is).
    approx_location: str | None = None


@dataclass
class EvaluationReport:
    results: list[RuleResult] = field(default_factory=list)
    compliance_score: float = 0.0
    status: ScanStatus = ScanStatus.NEEDS_REVIEW
    ruleset_version: str = "unknown"


@lru_cache(maxsize=1)
def _load_rules_cached(path_str: str, mtime: float) -> dict:
    with open(path_str, "r", encoding="utf-8") as f:
        return yaml.safe_load(f)


def load_rules() -> dict:
    """Reload transparently when the YAML file changes on disk."""
    path = settings.RULES_CONFIG_PATH
    mtime = path.stat().st_mtime
    return _load_rules_cached(str(path), mtime)


def _build_indexed_text(words: list[OcrWord]) -> tuple[str, list[tuple[int, int, OcrWord]]]:
    """Join OCR words with single spaces, tracking each word's [start, end) span."""
    parts: list[str] = []
    spans: list[tuple[int, int, OcrWord]] = []
    cursor = 0
    for w in words:
        start = cursor
        parts.append(w.text)
        end = start + len(w.text)
        spans.append((start, end, w))
        cursor = end + 1  # +1 for the joining space
    return " ".join(parts), spans


def _words_in_span(spans: list[tuple[int, int, OcrWord]], match_start: int, match_end: int) -> list[OcrWord]:
    return [w for (s, e, w) in spans if not (e <= match_start or s >= match_end)]


def _search_any(patterns: list[str], text: str) -> re.Match | None:
    for pattern in patterns:
        m = re.search(pattern, text)
        if m:
            return m
    return None


def _search_any_near(
    patterns: list[str], text: str, anchor: int, window: int = 40, allow_global_fallback: bool = True
) -> re.Match | None:
    """
    Like _search_any, but prefers a match near `anchor` (typically the end
    of a rule's own label-phrase match, e.g. right after "Best Before")
    before falling back to anywhere in the text. Matters when a label has
    two dates on it (mfg + best-before): a plain whole-text search for "a
    date" risks both rules grabbing the same nearest occurrence instead of
    the one that actually follows their own label. Looks forward from the
    anchor first (values conventionally follow their label on a package),
    then backward, then — only if allow_global_fallback — gives up and
    searches the whole text.

    allow_global_fallback=False is for a rule's own value_patterns (dates,
    quantities, prices): if nothing date/number-shaped appears within
    `window` of e.g. "Best Before" — say the label reads "Best Before: 9
    months from Mfg Date" with no date of its own printed — a whole-text
    fallback would silently grab an unrelated date/number from elsewhere on
    the label (here, the mfg date) and misreport it as this field's value.
    Better to report no value found than a wrong one borrowed from a
    different declaration. context_patterns (which gate pass/fail, e.g. "is
    there a currency amount near MRP at all") keep the global fallback.

    Uses Pattern.search(text, pos, endpos) rather than slicing the string:
    slicing would return match offsets relative to the slice (silently
    wrong once fed back into spans that index the original text), and it
    would also break \\b word-boundary matches right at the slice edge.
    search()'s pos/endpos restrict *where a match may occur* while still
    evaluating against the real surrounding text, and returned offsets stay
    relative to the original `text`.
    """
    hi = min(len(text), anchor + window)
    for pattern in patterns:
        m = re.compile(pattern).search(text, anchor, hi)
        if m:
            return m

    lo = max(0, anchor - window)
    for pattern in patterns:
        m = re.compile(pattern).search(text, lo, anchor)
        if m:
            return m

    return _search_any(patterns, text) if allow_global_fallback else None


def score_results(
    results: list[RuleResult], rules_config: dict, low_confidence: bool
) -> tuple[float, ScanStatus]:
    """
    Shared scoring/verdict logic, used by both the local OCR+regex engine and
    the vision-API engine (app/services/vision_service.py) so switching
    COMPLIANCE_ENGINE never changes how a score maps to a verdict.
    """
    rules_by_id = {rc["id"]: rc for rc in rules_config.get("rules", [])}
    scoring = _scoring_config(rules_config)

    weighted_total = 0.0
    weighted_passed = 0.0
    for r in results:
        rule_def = rules_by_id.get(r.rule_id)
        if rule_def is not None:
            mandatory = rule_def.get("mandatory", True)
            weight = scoring["severity_weights"].get(r.severity, 1.0) if mandatory else scoring["conditional_weight"]
        elif r.category == "readability":
            weight = scoring["readability_weight"]
        elif r.category == "value_validation":
            weight = scoring["value_validation_weight"]
        elif r.category == "safety_alert":
            weight = scoring["safety_alert_weight"]
        else:
            # Synthetic entries not otherwise recognized (e.g. from a future
            # engine addition) still count, at a neutral default weight.
            weight = 1.0
        weighted_total += weight
        if r.passed:
            weighted_passed += weight

    compliance_score = round((weighted_passed / weighted_total * 100.0) if weighted_total else 0.0, 1)

    major_mandatory_failed = any(
        r.category == "mandatory_declaration"
        and r.severity == "major"
        and not r.passed
        and rules_by_id.get(r.rule_id, {"mandatory": True}).get("mandatory", True)
        for r in results
    )
    # A failed "safety_alert" entry means value_checks.py's banned-substance
    # screen matched something in the curated list (see BANNED_SUBSTANCES in
    # value_checks.py) — that overrides the numeric score outright, the same
    # way a missing major declaration does, since a flagged banned substance
    # is a food-safety issue, not just a labelling gap.
    banned_substance_found = any(
        r.category == "safety_alert" and not r.passed for r in results
    )

    if low_confidence:
        status = ScanStatus.NEEDS_REVIEW
    elif major_mandatory_failed or banned_substance_found:
        status = ScanStatus.NON_COMPLIANT
    elif compliance_score >= scoring["compliant_threshold"]:
        status = ScanStatus.COMPLIANT
    else:
        status = ScanStatus.NEEDS_REVIEW

    return compliance_score, status


def evaluate(ocr_result: OcrResult, commodity_type_id: str | None = None) -> EvaluationReport:
    rules_config = load_rules()
    indexed_text, spans = _build_indexed_text(ocr_result.words)

    results: list[RuleResult] = []

    for rule in active_rules(rules_config, commodity_type_id):
        rule_id = rule["id"]
        label = rule["label"]
        category = rule.get("category", "mandatory_declaration")
        severity = rule.get("severity", "minor")
        mandatory = rule.get("mandatory", True)
        patterns = rule.get("patterns", [])
        context_patterns = rule.get("context_patterns")

        match = _search_any(patterns, indexed_text)
        passed = match is not None
        matched_text = match.group(0) if match else None
        # Tracks whichever span matched_text currently reflects (may be
        # swapped below), used only to compute the overlay bbox — kept
        # separate from `match` itself, which readability below still uses
        # unchanged (readability measures the label phrase's rendered size,
        # not whichever value span ends up displayed).
        bbox_span = (match.start(), match.end()) if match else None

        if passed and context_patterns:
            # Search near the rule's own match first (a busy label can carry
            # more than one number/date; this avoids e.g. net_quantity
            # grabbing a price that happens to appear earlier in the text).
            ctx_match = _search_any_near(context_patterns, indexed_text, match.end())
            if not ctx_match:
                passed = False  # e.g. found "MRP" label but no currency amount near it
            else:
                # Prefer the context match as the displayed/parsed evidence —
                # e.g. "500 g" or "Rs. 149.00" is more useful than the bare
                # "Net Wt" / "MRP" label text both for the user and for the
                # value-sanity checks in value_checks.py, which parse
                # matched_text for a number/date.
                matched_text = ctx_match.group(0)
                bbox_span = (ctx_match.start(), ctx_match.end())

        value_patterns = rule.get("value_patterns")
        if passed and value_patterns:
            # Same idea as the context-match preference above, but never
            # gates pass/fail — just swaps in the actual value (e.g. a real
            # date) for display and for value_checks.py to parse, if one is
            # found near this rule's own match. Deliberately no global
            # fallback here (see _search_any_near's docstring): a value that
            # isn't near this rule's own label text is more likely to belong
            # to a different declaration than to this one, and reporting a
            # wrong borrowed value is worse than reporting none.
            value_match = _search_any_near(value_patterns, indexed_text, match.end(), allow_global_fallback=False)
            if value_match:
                matched_text = value_match.group(0)
                bbox_span = (value_match.start(), value_match.end())

        bbox = None
        if passed and bbox_span:
            bbox_words = _words_in_span(spans, bbox_span[0], bbox_span[1])
            if bbox_words and ocr_result.image_width and ocr_result.image_height:
                left = min(w.left for w in bbox_words)
                top = min(w.top for w in bbox_words)
                right = max(w.left + w.width for w in bbox_words)
                bottom = max(w.top + w.height for w in bbox_words)
                bbox = {
                    "left": left / ocr_result.image_width,
                    "top": top / ocr_result.image_height,
                    "width": (right - left) / ocr_result.image_width,
                    "height": (bottom - top) / ocr_result.image_height,
                }

        detail = None if passed else rule.get("hint")

        results.append(
            RuleResult(
                rule_id=rule_id,
                rule_label=label,
                category=category,
                passed=passed,
                severity=severity,
                matched_text=matched_text,
                detail=detail,
                bbox=bbox,
            )
        )

        # Readability sub-check: only meaningful when the declaration matched
        # to specific OCR words we can measure, and only for mandatory rules.
        if passed and match and mandatory:
            words_hit = _words_in_span(spans, match.start(), match.end())
            if words_hit and ocr_result.image_height:
                min_height = min(w.height for w in words_hit)
                height_ratio = min_height / ocr_result.image_height
                readable = height_ratio >= settings.MIN_READABLE_TEXT_HEIGHT_RATIO
                results.append(
                    RuleResult(
                        rule_id=f"{rule_id}__readability",
                        rule_label=f"{label} — text size/readability",
                        category="readability",
                        passed=readable,
                        severity="minor",
                        matched_text=matched_text,
                        detail=(
                            None
                            if readable
                            else (
                                f"Matched text occupies only ~{height_ratio*100:.2f}% of image "
                                "height — likely too small to read on the physical package. "
                                "Verify against a printed sample; this is an image-based estimate, "
                                "not a calibrated mm measurement."
                            )
                        ),
                    )
                )

    # Deferred import: value_checks.py imports RuleResult from this module at
    # its top level, so importing it back at module scope here would be
    # circular. Importing inside the function avoids that.
    from app.services.value_checks import apply_value_checks
    results = apply_value_checks(results, rules_config, commodity_type_id, full_text=indexed_text)

    low_ocr_confidence = ocr_result.mean_confidence < 40.0
    compliance_score, status = score_results(results, rules_config, low_ocr_confidence)

    return EvaluationReport(
        results=results,
        compliance_score=compliance_score,
        status=status,
        ruleset_version=rules_config.get("version", "unknown"),
    )
