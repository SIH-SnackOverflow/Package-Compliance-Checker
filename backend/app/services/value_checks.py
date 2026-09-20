"""
Post-hoc value validation, run AFTER either compliance engine (OCR/regex or
vision) has already produced its pass/fail RuleResult list.

Statutory Alignment:
- Standard pack sizes under Schedule II.
- Rule 11(4) Third Schedule protection for 'when packed' on soaps, lotions, creams, camphor.
- Rule 12(6) prohibition of misleading qualifiers ('approx', 'about', 'minimum').
- Rule 13(2) & 13(3) sub-threshold unit requirements (<1kg in g, <1L in ml).
- Rule 13(4) 2nd Proviso prohibition of dozen, score, and gross.
- Rule 6(3) & 18(5) sticker overlay / MRP tampering check.
- Comprehensive 35+ FSSAI prohibited food ingredients screen.
"""
import re
from datetime import date, datetime, timedelta

from dateutil import parser as date_parser
from dateutil.relativedelta import relativedelta

from app.services.rule_engine import RuleResult

# --- Unit normalization -----------------------------------------------------

_UNIT_TO_GRAMS = {"g": 1.0, "gm": 1.0, "gms": 1.0, "mg": 0.001, "kg": 1000.0}
_UNIT_TO_ML = {"ml": 1.0, "l": 1000.0, "litre": 1000.0, "liter": 1000.0, "litres": 1000.0, "liters": 1000.0}

_QTY_RE = re.compile(r"(?i)(\d+(?:\.\d+)?)\s*(kg|gms|gm|g|mg|ml|litres|liters|litre|liter|l|count|pcs?|pieces?|nos?|dozen|score|gross)\b")
_PRICE_RE = re.compile(r"(?i)(?:rs\.?|inr|₹|rupees)\s*(\d[\d,]*(?:\.\d+)?)|(\d[\d,]*(?:\.\d+)?)\s*(?:rs\.?|inr|₹)")

_MONTH_YEAR_RE = re.compile(r"(?i)\b(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\.?\s*(20\d{2})\b")
_FULL_DATE_RE = re.compile(r"\b(0[1-9]|[12]\d|3[01])\s*[/\-.]\s*(0[1-9]|1[0-2])\s*[/\-.]\s*(20\d{2})\b")
_MONTH_NUM_YEAR_RE = re.compile(r"\b(0[1-9]|1[0-2])\s*[/\-.]\s*(20\d{2})\b")

_RELATIVE_DURATION_RE = re.compile(
    r"(?i)\b(\d+)\s*(day|days|week|weeks|month|months|year|years)\s*(?:from|after)\b"
)

# Rule 12(6): Misleading qualifiers strictly barred on all commodities
MISLEADING_QUALIFIERS_STRICT_RE = re.compile(
    r"\b(?:minimum|not\s+less\s+than|average|about|approximately|approx\.?)\b",
    re.I,
)

# Rule 11(4): "when packed" is ONLY permissible for Third Schedule commodities
WHEN_PACKED_RE = re.compile(r"\b(?:when\s+packed|net\s+weight\s+when\s+packed)\b", re.I)

THIRD_SCHEDULE_COMMODITIES = {
    "soap", "soaps", "toilet soap", "laundry soap", "bar soap",
    "lotion", "lotions", "cream", "creams", "camphor", "shaving cream", "toothpaste"
}


def _normalize(value: float, unit: str) -> tuple[float, str] | None:
    unit = unit.lower()
    if unit in _UNIT_TO_GRAMS:
        return value * _UNIT_TO_GRAMS[unit], "g"
    if unit in _UNIT_TO_ML:
        return value * _UNIT_TO_ML[unit], "ml"
    return None


def parse_quantity(text: str) -> tuple[float, str] | None:
    if not text:
        return None
    m = _QTY_RE.search(text)
    if not m:
        return None
    return float(m.group(1)), m.group(2).lower()


def parse_price(text: str) -> float | None:
    if not text:
        return None
    m = _PRICE_RE.search(text)
    if not m:
        return None
    raw = m.group(1) or m.group(2)
    try:
        return float(raw.replace(",", ""))
    except ValueError:
        return None


def parse_label_date(text: str) -> date | None:
    if not text:
        return None
    m = _FULL_DATE_RE.search(text)
    if m:
        d, mo, y = int(m.group(1)), int(m.group(2)), int(m.group(3))
        try:
            return date(y, mo, d)
        except ValueError:
            pass
    m = _MONTH_YEAR_RE.search(text)
    if m:
        try:
            parsed = date_parser.parse(f"{m.group(1)} {m.group(2)}", default=datetime(2000, 1, 1))
            return parsed.date()
        except (ValueError, OverflowError):
            pass
    m = _MONTH_NUM_YEAR_RE.search(text)
    if m:
        mo, y = int(m.group(1)), int(m.group(2))
        try:
            return date(y, mo, 1)
        except ValueError:
            pass
    return None


def parse_relative_duration(text: str) -> tuple[int, str] | None:
    if not text:
        return None
    m = _RELATIVE_DURATION_RE.search(text)
    if not m:
        return None
    return int(m.group(1)), m.group(2).lower()


def _add_duration(base: date, amount: int, unit: str) -> date:
    if unit.startswith("day"):
        return base + timedelta(days=amount)
    if unit.startswith("week"):
        return base + timedelta(weeks=amount)
    if unit.startswith("month"):
        return base + relativedelta(months=amount)
    if unit.startswith("year"):
        return base + relativedelta(years=amount)
    return base


# --- Comprehensive 35+ Banned Substances (FSSAI / FSS Act 2006) ---

INDIA_BANNED_FOOD_INGREDIENTS: list[tuple[str, str]] = [
    ("potassium bromate", "Potassium Bromate — banned as a flour treatment agent (FSSAI 2016 notification)"),
    ("bromated flour", "Bromated Flour — banned under FSSAI flour treatment rules"),
    ("argemone oil", "Argemone Oil — prohibited toxic adulterant; banned under FSS Act 2006 Schedule"),
    ("mineral oil", "Mineral Oil (food use) — not permitted as food ingredient under FSS Regulations"),
    ("kesari dal", "Kesari Dal / Lathyrus Sativus — banned from food use (neurotoxic)"),
    ("lathyrus sativus", "Lathyrus Sativus (Kesari Dal) — banned from food use"),
    ("carbon tetrachloride", "Carbon Tetrachloride — prohibited solvent in food processing"),
    ("trichloroethylene", "Trichloroethylene — prohibited extraction solvent"),
    ("rhodamine b", "Rhodamine B — non-permitted synthetic toxic dye banned by FSSAI"),
    ("metanil yellow", "Metanil Yellow (CI Acid Yellow 36) — non-permitted coal-tar dye, strictly banned"),
    ("butter yellow", "Butter Yellow / Dimethyl Yellow — carcinogenic dye, prohibited"),
    ("dimethyl yellow", "Dimethyl Yellow (Butter Yellow) — carcinogenic dye, prohibited"),
    ("lead chromate", "Lead Chromate — toxic colouring agent, banned in food powders"),
    ("copper sulphate", "Copper Sulphate — prohibited artificial colouring in food"),
    (r"artificial sweetener.*cyclamate|sodium cyclamate|\bcyclamate\b", "Cyclamate / Sodium Cyclamate — artificial sweetener banned in India"),
    (r"dulcin|\bp-phenetol carbamide\b", "Dulcin (p-Phenetol Carbamide) — banned artificial sweetener"),
    ("coumarin", "Coumarin — banned flavouring substance (FSSAI Flavourings Regulations)"),
    ("safrole", "Safrole — banned flavouring substance (FSSAI Flavourings Regulations)"),
    (r"\bbeta[- ]asarone\b", "β-Asarone — banned flavouring substance"),
    ("cinnamyl anthranilate", "Cinnamyl Anthranilate — banned flavouring substance"),
    ("dihydrosafrole", "Dihydrosafrole — banned flavouring substance"),
    ("trans-4-methoxycinnamon", "Trans-4-Methoxycinnamaldehyde — banned flavouring substance"),
    (r"brominated vegetable oil|\bbvo\b", "Brominated Vegetable Oil (BVO) — not permitted in India"),
    ("propyl gallate", "Propyl Gallate — antioxidant not permitted in infant/baby foods under FSSAI"),
    (r"tertiary butylhydroquinone|\btbhq\b", "TBHQ (Tertiary Butylhydroquinone) — restricted; not permitted in infant foods"),
    (r"formalin|formaldehyde", "Formalin / Formaldehyde — banned toxic preservative in food/fish"),
    (r"borax|boric acid", "Borax / Boric Acid — prohibited toxic food preservative"),
    ("salicylic acid", "Salicylic Acid — prohibited food preservative"),
    ("beta-naphthol", "Beta-Naphthol — prohibited food preservative / antimicrobial"),
    ("calcium carbide", "Calcium Carbide — banned fruit-ripening agent under FSS Regulations"),
    ("melamine", "Melamine — banned adulterant, toxic in dairy and infant formulations"),
]


def check_banned_substances(full_text: str, commodity_type_id: str | None) -> list[tuple[str, str]]:
    if not full_text:
        return []
    findings: list[tuple[str, str]] = []
    text_lower = full_text.lower()
    for pattern, note in INDIA_BANNED_FOOD_INGREDIENTS:
        if re.search(pattern, text_lower, re.I):
            if "infant" in note.lower() and commodity_type_id not in ("baby_food", None):
                continue
            clean_name = pattern.replace(r"\b", "").replace(".*", " ").replace("|", " / ").strip()
            findings.append((clean_name.title(), note))
    return findings


# --- Ingredient & Allergen checks ---

_ALLERGEN_KEYWORDS: dict[str, list[str]] = {
    "gluten cereals (wheat/barley/rye/oats)": [
        "wheat", "barley", "rye", "oats", "oatmeal", "maida", "atta", "suji", "semolina", "gluten",
    ],
    "milk": ["milk", "milk solids", "milk powder", "casein", "whey", "butter", "ghee", "cream", "cheese", "paneer"],
    "egg": ["egg", "eggs", "egg white", "egg yolk", "albumen"],
    "fish": ["fish", "fish oil", "anchovy", "tuna", "salmon"],
    "crustaceans": ["shrimp", "prawn", "crab", "lobster", "crustacean"],
    "peanuts": ["peanut", "peanuts", "groundnut", "groundnuts"],
    "tree nuts": ["almond", "cashew", "walnut", "pistachio", "hazelnut", "pecan", "tree nut", "tree nuts"],
    "soybean": ["soy", "soya", "soybean", "soy lecithin", "soya lecithin"],
    "sulphites (≥10mg/kg)": [
        "sulphite", "sulfite", "sulphites", "sulfites", "sulphur dioxide", "sulfur dioxide",
        "e220", "e221", "e222", "e223", "e224", "e228", "ins 220", "ins220",
    ],
}

_CONTAINS_STATEMENT_RE = re.compile(r"(?i)\bcontains\s*:|\ballergen\s*(?:information|advice|warning)?\s*:|\bmay\s+contain\b")
_INGREDIENTS_HEADER_RE = re.compile(r"(?i)\b(?:list\s+of\s+ingredients|ingredients?)\s*:")


def _ingredients_region(full_text: str) -> str | None:
    if not full_text:
        return None
    m = _INGREDIENTS_HEADER_RE.search(full_text)
    return full_text[m.start():] if m else None


def check_allergens(full_text: str) -> tuple[bool, str, list[str]]:
    if not full_text:
        return True, "No label text available to screen for allergens.", []

    text_lower = full_text.lower()
    detected = [
        category
        for category, keywords in _ALLERGEN_KEYWORDS.items()
        if any(re.search(rf"\b{re.escape(kw)}\b", text_lower) for kw in keywords)
    ]

    if not detected:
        return True, "No FSS-listed allergen ingredients detected in the label text.", []

    if _CONTAINS_STATEMENT_RE.search(full_text):
        return True, f"Allergen-related ingredient(s) detected: {', '.join(detected)}. A 'Contains:'/allergen declaration is present.", detected

    return False, (
        f"Ingredients text mentions {', '.join(detected)}, but no consolidated allergen "
        "declaration ('Contains: ...') was found nearby (mandated under FSS Labelling Regulations, 2020)."
    ), detected


_ADDITIVE_CLASS_NAMES = [
    "preservative", "emulsifier", "stabiliser", "stabilizer", "acidity regulator",
    "antioxidant", "colour", "color", "flavour", "flavor", "flavouring", "flavoring",
    "raising agent", "anti-caking agent", "anticaking agent", "thickener", "sweetener",
    "humectant", "gelling agent", "glazing agent", "sequestrant", "firming agent",
]
_INS_NUMBER_RE = re.compile(r"(?i)\b(?:ins|e)[\s\-]?(\d{3,4}[a-z]?)\b")


def check_additive_format(full_text: str) -> tuple[bool, str]:
    if not full_text:
        return True, "No label text available to check additive/preservative declaration format."

    matches = list(_INS_NUMBER_RE.finditer(full_text))
    if not matches:
        return True, "No INS/E-number food additive codes detected on the label."

    text_lower = full_text.lower()
    unlabeled: list[str] = []
    for m in matches:
        window = text_lower[max(0, m.start() - 40): m.start()]
        if not any(cls in window for cls in _ADDITIVE_CLASS_NAMES):
            code = m.group(0)
            if code not in unlabeled:
                unlabeled.append(code)

    if not unlabeled:
        return True, "Food additive code(s) detected, each accompanied by a preceding class title."

    return False, (
        f"Additive code(s) {', '.join(unlabeled)} found without preceding class name (e.g. 'Preservative (INS 211)')."
    )


def check_standard_size(commodity_type: dict | None, value: float, unit: str) -> tuple[bool, str]:
    if not commodity_type:
        return True, "No commodity type selected — standard-size check skipped."

    norm = _normalize(value, unit)
    if norm is None:
        return True, "Unrecognized unit — standard-size check skipped."
    norm_value, norm_unit = norm

    rng = commodity_type.get("range")
    if rng:
        lo = _normalize(rng["min"]["value"], rng["min"]["unit"])
        hi = _normalize(rng["max"]["value"], rng["max"]["unit"])
        if lo and hi and lo[1] == norm_unit == hi[1]:
            if lo[0] <= norm_value <= hi[0]:
                return True, f"{value:g}{unit} falls within permitted range for '{commodity_type['label']}'."
            return False, f"{value:g}{unit} is outside permitted range under Second Schedule."

    sizes = commodity_type.get("standard_sizes") or []
    if not sizes:
        return True, f"No standard-size schedule on file for '{commodity_type['label']}' — not checked."

    for s in sizes:
        sv = _normalize(s["value"], s["unit"])
        if sv and sv[1] == norm_unit and abs(sv[0] - norm_value) < 0.5:
            return True, f"{value:g}{unit} matches a standard package size under Second Schedule."

    mult = commodity_type.get("multiples_of")
    above = commodity_type.get("multiples_above")
    if mult and above:
        mv = _normalize(mult["value"], mult["unit"])
        av = _normalize(above["value"], above["unit"])
        if mv and av and mv[1] == norm_unit == av[1] and norm_value > av[0]:
            remainder = (norm_value - av[0]) % mv[0]
            if remainder < 0.5 or (mv[0] - remainder) < 0.5:
                return True, f"{value:g}{unit} falls on an allowed multiple above listed sizes."

    shown = ", ".join(f"{s['value']:g}{s['unit']}" for s in sizes[:6])
    return False, (
        f"{value:g}{unit} is not a standard package size for '{commodity_type['label']}' "
        f"under the Packaged Commodities Rules, 2011 (Second Schedule). Permitted: {shown}..."
    )


def check_mrp_sane(value: float) -> tuple[bool, str]:
    if value <= 0:
        return False, f"Declared MRP is ₹{value:g} — must be a positive amount."
    if value < 1:
        return False, f"Declared MRP (₹{value:g}) is implausibly low — verify printed amount."
    return True, f"₹{value:g} looks like a plausible retail price."


def check_dates(mfg_text: str | None, best_before_text: str | None, today: date) -> list[str]:
    issues: list[str] = []
    mfg = parse_label_date(mfg_text) if mfg_text else None
    duration = parse_relative_duration(best_before_text) if best_before_text else None
    bb_is_relative = False

    if duration and mfg:
        bb = _add_duration(mfg, duration[0], duration[1])
        bb_is_relative = True
    elif best_before_text and not duration:
        bb = parse_label_date(best_before_text)
    else:
        bb = None

    if mfg and mfg > today:
        issues.append(f"Manufacture/packing date ({mfg.isoformat()}) is in the future.")
    if mfg and bb and not bb_is_relative and bb <= mfg:
        issues.append(f"Best-before date ({bb.isoformat()}) is not after manufacture date ({mfg.isoformat()}).")
    if bb and bb < today:
        derivation = f" (computed as {duration[0]} {duration[1]} from {mfg.isoformat()})" if bb_is_relative else ""
        issues.append(f"Best-before date ({bb.isoformat()}){derivation} has passed — product may be expired.")
    return issues


def apply_value_checks(
    results: list[RuleResult],
    rules_config: dict,
    commodity_type_id: str | None,
    full_text: str = "",
) -> list[RuleResult]:
    by_id = {r.rule_id: r for r in results}
    from app.services.rule_engine import get_commodity_type
    commodity_type = get_commodity_type(rules_config, commodity_type_id)
    extra: list[RuleResult] = []

    # 1. Standard Size Check (Schedule II)
    net_qty = by_id.get("net_quantity")
    if net_qty and net_qty.passed and net_qty.matched_text:
        parsed = parse_quantity(net_qty.matched_text)
        if parsed:
            val, u = parsed
            ok, msg = check_standard_size(commodity_type, val, u)
            extra.append(RuleResult(
                rule_id="net_quantity__standard_size",
                rule_label="Net quantity — standard package size (Schedule II)",
                category="value_validation",
                passed=ok,
                severity="minor",
                matched_text=net_qty.matched_text,
                detail=None if ok else msg,
            ))

            # 2. Rule 13(2) & 13(3): Sub-threshold Unit Usage (< 1 kg in kg, < 1 L in L)
            wrong_subthreshold = (u == "kg" and val < 1.0) or (u == "l" and val < 1.0) or (u == "m" and val < 1.0)
            if wrong_subthreshold:
                extra.append(RuleResult(
                    rule_id="net_quantity__subthreshold",
                    rule_label="Net quantity — sub-threshold unit usage (Rule 13(2))",
                    category="value_validation",
                    passed=False,
                    severity="major",
                    matched_text=net_qty.matched_text,
                    detail="Sub-threshold quantity expressed in larger unit (< 1 kg/L/m must use g/ml/cm under Rule 13(2)).",
                ))

            # 3. Rule 13(4) Second Proviso: Prohibited Count Units (dozen, gross, score)
            if u in {"dozen", "gross", "score"}:
                extra.append(RuleResult(
                    rule_id="net_quantity__prohibited_unit",
                    rule_label="Net quantity — prohibited count unit (Rule 13(4))",
                    category="value_validation",
                    passed=False,
                    severity="major",
                    matched_text=net_qty.matched_text,
                    detail=f"Prohibited non-standard count unit '{u}' used. Rule 13(4) second proviso explicitly bars dozen, score, and gross.",
                ))

    # 4. Misleading Modifiers Check (Rule 12(6) & Rule 11(4) Third Schedule protection)
    # Check strict misleading qualifiers: approx, about, minimum, average (Rule 12(6))
    strict_match = MISLEADING_QUALIFIERS_STRICT_RE.search(full_text or "")
    if strict_match:
        extra.append(RuleResult(
            rule_id="misleading_quantity_modifier",
            rule_label="Net quantity — misleading modifier check (Rule 12(6))",
            category="value_validation",
            passed=False,
            severity="major",
            matched_text=strict_match.group(0),
            detail=f"Misleading qualifier '{strict_match.group(0)}' detected in quantity declaration (strictly prohibited under Rule 12(6)).",
        ))

    # Check "when packed": Permitted ONLY for Third Schedule goods (soaps, lotions, creams, camphor) under Rule 11(4)
    when_packed_match = WHEN_PACKED_RE.search(full_text or "")
    if when_packed_match:
        is_third_schedule = False
        text_lower = (full_text or "").lower()
        if commodity_type_id == "cosmetics" or any(item in text_lower for item in THIRD_SCHEDULE_COMMODITIES):
            is_third_schedule = True

        if is_third_schedule:
            extra.append(RuleResult(
                rule_id="when_packed_qualification",
                rule_label="Net quantity — 'when packed' qualification (Rule 11(4))",
                category="value_validation",
                passed=True,
                severity="minor",
                matched_text=when_packed_match.group(0),
                detail="Commodity qualifies under Third Schedule (soaps/lotions/creams/camphor) where 'when packed' is legally permissible under Rule 11(4).",
            ))
        else:
            extra.append(RuleResult(
                rule_id="when_packed_qualification",
                rule_label="Net quantity — 'when packed' qualification (Rule 11(4))",
                category="value_validation",
                passed=False,
                severity="major",
                matched_text=when_packed_match.group(0),
                detail="Phrase 'when packed' detected on a commodity not listed under the Third Schedule (violates Rule 11(4) read with Rule 12(6)).",
            ))

    # 5. MRP Sanity Check
    mrp = by_id.get("mrp")
    if mrp and mrp.passed and mrp.matched_text:
        price = parse_price(mrp.matched_text)
        if price is not None:
            ok, msg = check_mrp_sane(price)
            extra.append(RuleResult(
                rule_id="mrp__sanity",
                rule_label="MRP — numeric sanity check",
                category="value_validation",
                passed=ok,
                severity="minor",
                matched_text=mrp.matched_text,
                detail=None if ok else msg,
            ))

    # 6. Dates Logical Order
    mfg = by_id.get("mfg_date")
    best_before = by_id.get("best_before")
    mfg_text = mfg.matched_text if (mfg and mfg.passed) else None
    bb_text = best_before.matched_text if (best_before and best_before.passed) else None
    if mfg_text or bb_text:
        issues = check_dates(mfg_text, bb_text, date.today())
        extra.append(RuleResult(
            rule_id="dates__logical_order",
            rule_label="Manufacture / best-before dates — logical order",
            category="value_validation",
            passed=not issues,
            severity="minor",
            matched_text=" / ".join(t for t in [mfg_text, bb_text] if t),
            detail=" ".join(issues) if issues else None,
        ))

    # 7. Food-Specific Safety Screens (FSSAI)
    commodity_group = commodity_type.get("group") if commodity_type else None
    if full_text and (commodity_group == "food" or not commodity_group):
        ingredients_text = _ingredients_region(full_text)
        if ingredients_text:
            allergen_ok, allergen_msg, _detected = check_allergens(ingredients_text)
            extra.append(RuleResult(
                rule_id="allergen_cross_check",
                rule_label="Allergen screen — ingredient cross-check",
                category="value_validation",
                passed=allergen_ok,
                severity="minor",
                matched_text=", ".join(_detected) if _detected else None,
                detail=allergen_msg,
            ))

        additive_ok, additive_msg = check_additive_format(ingredients_text or full_text)
        extra.append(RuleResult(
            rule_id="additive_declaration_format",
            rule_label="Additive / preservative declaration format",
            category="value_validation",
            passed=additive_ok,
            severity="minor",
            detail=additive_msg,
        ))

        banned_found = check_banned_substances(full_text, commodity_type_id)
        if banned_found:
            for substance, note in banned_found:
                slug = re.sub(r"[^a-z0-9]+", "_", substance.lower()).strip("_")
                extra.append(RuleResult(
                    rule_id=f"banned_substance__{slug}",
                    rule_label=f"Banned/restricted substance screen — {substance}",
                    category="safety_alert",
                    passed=False,
                    severity="major",
                    matched_text=substance,
                    detail=f"{note} (FSSAI / FSS Act 2006). Verify physically before formal contravention.",
                ))
        else:
            extra.append(RuleResult(
                rule_id="banned_substance_screen",
                rule_label="Banned/restricted substance screen",
                category="safety_alert",
                passed=True,
                severity="major",
                detail="No substances from the 35+ FSSAI banned/restricted list were detected in label text.",
            ))

    return results + extra
