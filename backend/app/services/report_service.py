"""Generate PDF compliance documents for a scan (reportlab, no external deps)."""
from pathlib import Path

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import (
    SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, Image as RLImage
)

from app.core.config import settings
from app.models.db_models import Scan

_FONTS_DIR = Path(__file__).resolve().parent.parent / "assets" / "fonts"

# Register font if present; gracefully fall back to Helvetica
try:
    pdfmetrics.registerFont(TTFont("DejaVuSans", str(_FONTS_DIR / "DejaVuSans.ttf")))
    pdfmetrics.registerFont(TTFont("DejaVuSans-Bold", str(_FONTS_DIR / "DejaVuSans-Bold.ttf")))
    pdfmetrics.registerFontFamily(
        "DejaVuSans", normal="DejaVuSans", bold="DejaVuSans-Bold",
        italic="DejaVuSans", boldItalic="DejaVuSans-Bold",
    )
    FONT = "DejaVuSans"
    FONT_BOLD = "DejaVuSans-Bold"
except Exception:
    FONT = "Helvetica"
    FONT_BOLD = "Helvetica-Bold"


def generate_pdf_report(scan: Scan) -> str:
    styles = getSampleStyleSheet()
    title_style = ParagraphStyle(
        "TitleCustom", parent=styles["Title"], fontName=FONT_BOLD, fontSize=16, spaceAfter=4
    )
    sub_style = ParagraphStyle("Sub", parent=styles["Normal"], fontName=FONT, textColor=colors.grey)
    heading_style = ParagraphStyle("Heading2Custom", parent=styles["Heading2"], fontName=FONT_BOLD)

    out_path = settings.REPORTS_DIR / f"{scan.id}.pdf"
    doc = SimpleDocTemplate(
        str(out_path), pagesize=A4,
        topMargin=18 * mm, bottomMargin=18 * mm, leftMargin=18 * mm, rightMargin=18 * mm,
    )

    story = []
    story.append(Paragraph("Automated Package Compliance System", title_style))
    story.append(Paragraph("SIH26034 — Legal Metrology (Packaged Commodities) Rules, 2011", sub_style))
    story.append(Spacer(1, 10 * mm))

    status_color = {
        "compliant": colors.HexColor("#1a7f37"),
        "non_compliant": colors.HexColor("#c41e3a"),
        "needs_review": colors.HexColor("#b8860b"),
    }.get(scan.status.value if hasattr(scan.status, "value") else scan.status, colors.grey)

    meta_table = Table(
        [
            ["Scan ID", scan.id],
            ["Product", scan.product_name or "—"],
            ["Scanned at", scan.created_at.strftime("%Y-%m-%d %H:%M UTC")],
            ["Ruleset version", scan.ruleset_version or "—"],
            ["Compliance score", f"{scan.compliance_score:.1f} / 100"],
            ["Status", (scan.status.value if hasattr(scan.status, "value") else scan.status).replace("_", " ").upper()],
        ],
        colWidths=[45 * mm, 120 * mm],
    )
    meta_table.setStyle(TableStyle([
        ("FONTNAME", (0, 0), (-1, -1), FONT),
        ("FONTNAME", (0, 0), (0, -1), FONT_BOLD),
        ("FONTSIZE", (0, 0), (-1, -1), 10),
        ("TEXTCOLOR", (1, 5), (1, 5), status_color),
        ("FONTNAME", (1, 5), (1, 5), FONT_BOLD),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
        ("TOPPADDING", (0, 0), (-1, -1), 4),
        ("LINEBELOW", (0, 0), (-1, -1), 0.4, colors.HexColor("#dddddd")),
    ]))
    story.append(meta_table)
    story.append(Spacer(1, 8 * mm))

    if scan.image_path and Path(scan.image_path).exists():
        try:
            img = RLImage(scan.image_path, width=70 * mm, height=70 * mm, kind="proportional")
            story.append(img)
            story.append(Spacer(1, 6 * mm))
        except Exception:
            pass

    story.append(Paragraph("Declaration Checklist", heading_style))
    rows = [["#", "Check", "Category", "Result", "Detail"]]
    for i, r in enumerate(scan.declaration_results, start=1):
        rows.append([
            str(i),
            r.rule_label,
            r.category or "—",
            "PASS" if r.passed else "FAIL",
            (r.detail or r.matched_text or "—")[:90],
        ])

    table = Table(rows, colWidths=[8 * mm, 48 * mm, 28 * mm, 15 * mm, 61 * mm], repeatRows=1)
    table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1f2937")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("FONTNAME", (0, 0), (-1, -1), FONT),
        ("FONTNAME", (0, 0), (-1, 0), FONT_BOLD),
        ("FONTSIZE", (0, 0), (-1, -1), 8),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("GRID", (0, 0), (-1, -1), 0.3, colors.HexColor("#e5e7eb")),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#f9fafb")]),
    ]))
    for i, r in enumerate(scan.declaration_results, start=1):
        color = colors.HexColor("#1a7f37") if r.passed else colors.HexColor("#c41e3a")
        table.setStyle(TableStyle([("TEXTCOLOR", (3, i), (3, i), color), ("FONTNAME", (3, i), (3, i), FONT_BOLD)]))

    story.append(table)
    story.append(Spacer(1, 8 * mm))
    story.append(Paragraph(
        "Generated by the Automated Package Compliance System prototype (SIH26034). "
        "This report is a decision-support aid for enforcement review, not a substitute "
        "for manual verification against the physical package.",
        sub_style,
    ))

    doc.build(story)
    return str(out_path)


def generate_notice_pdf(scan: Scan, rules_config: dict) -> str:
    """Formal 'Notice of Contravention' citing statute sections and penalties."""
    styles = getSampleStyleSheet()
    title_style = ParagraphStyle("NoticeTitle", parent=styles["Title"], fontName=FONT_BOLD, fontSize=15, spaceAfter=2)
    sub_style = ParagraphStyle("NoticeSub", parent=styles["Normal"], fontName=FONT, textColor=colors.grey, fontSize=9)
    body_style = ParagraphStyle("NoticeBody", parent=styles["Normal"], fontName=FONT, fontSize=9.5, leading=13)
    section_style = ParagraphStyle(
        "NoticeSection", parent=styles["Heading3"], fontName=FONT_BOLD, spaceBefore=8, spaceAfter=3
    )
    disclaimer_style = ParagraphStyle(
        "NoticeDisclaimer", parent=styles["Normal"], fontName=FONT,
        fontSize=7.5, textColor=colors.HexColor("#888888"), leading=10,
    )

    rules_by_id = {r["id"]: r for r in rules_config.get("rules", [])}
    failed_declarations = [
        r for r in scan.declaration_results
        if r.category == "mandatory_declaration" and r.severity == "major" and not r.passed
    ]
    safety_flags = [
        r for r in scan.declaration_results
        if r.category == "safety_alert" and not r.passed
    ]

    out_path = settings.REPORTS_DIR / f"{scan.id}-notice.pdf"
    doc = SimpleDocTemplate(
        str(out_path), pagesize=A4,
        topMargin=18 * mm, bottomMargin=18 * mm, leftMargin=18 * mm, rightMargin=18 * mm,
    )

    story = []
    story.append(Paragraph("NOTICE OF CONTRAVENTION", title_style))
    story.append(Paragraph(
        "Automated Package Compliance System (SIH26034) — decision-support draft, "
        "for review by an authorised Legal Metrology officer before issuance.",
        sub_style,
    ))
    story.append(Spacer(1, 6 * mm))

    meta_table = Table(
        [
            ["Product", scan.product_name or scan.image_filename],
            ["Scan ID", scan.id],
            ["Inspected at", scan.created_at.strftime("%Y-%m-%d %H:%M UTC")],
            ["Compliance score", f"{scan.compliance_score:.1f} / 100"],
            ["Contraventions found", str(len(failed_declarations) + len(safety_flags))],
        ],
        colWidths=[45 * mm, 120 * mm],
    )
    meta_table.setStyle(TableStyle([
        ("FONTNAME", (0, 0), (-1, -1), FONT),
        ("FONTNAME", (0, 0), (0, -1), FONT_BOLD),
        ("FONTSIZE", (0, 0), (-1, -1), 10),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
        ("TOPPADDING", (0, 0), (-1, -1), 4),
        ("LINEBELOW", (0, 0), (-1, -1), 0.4, colors.HexColor("#dddddd")),
    ]))
    story.append(meta_table)
    story.append(Spacer(1, 6 * mm))

    if not failed_declarations and not safety_flags:
        story.append(Paragraph(
            "No major mandatory-declaration contraventions or banned-substance flags were "
            "identified for this scan. This notice is not applicable.",
            body_style,
        ))
    else:
        if failed_declarations:
            story.append(Paragraph("A. Missing or Non-Compliant Declarations", section_style))
            story.append(Paragraph(
                "The above package was found, on automated inspection, not to bear the following "
                "declarations required under the Legal Metrology Act, 2009 and the Legal Metrology "
                "(Packaged Commodities) Rules, 2011. The responsible manufacturer/packer/importer is "
                "liable to make good the declaration and may be liable to the penalties cited below.",
                body_style,
            ))
            for i, r in enumerate(failed_declarations, start=1):
                rule_def = rules_by_id.get(r.rule_id, {})
                story.append(Paragraph(f"{i}. {r.rule_label}", section_style))
                detail = r.detail or rule_def.get("hint") or "Not found on the label as photographed."
                legal_section = rule_def.get("legal_section", "—")
                penalty_text = rule_def.get("penalty_text", "See the Legal Metrology Act, 2009 for applicable penalties.")
                story.append(Paragraph(f"<b>Finding:</b> {detail}", body_style))
                story.append(Paragraph(f"<b>Legal basis:</b> {legal_section}", body_style))
                story.append(Paragraph(f"<b>Penalty (indicative):</b> {penalty_text}", body_style))
                story.append(Spacer(1, 2 * mm))

        if safety_flags:
            story.append(Paragraph("B. Banned / Restricted Substance Flags", section_style))
            story.append(Paragraph(
                "Automated keyword screening of the extracted label text flagged the following "
                "substance(s) as banned or restricted under Indian food-safety regulations. This is "
                "a decision-support keyword screen, not a certified laboratory test — confirm by lab "
                "analysis before treating this as a confirmed contravention.",
                body_style,
            ))
            for i, r in enumerate(safety_flags, start=1):
                story.append(Paragraph(f"{i}. {r.matched_text or r.rule_label}", section_style))
                detail = r.detail or "Flagged substance detected in the extracted label text."
                story.append(Paragraph(f"<b>Finding:</b> {detail}", body_style))
                story.append(Paragraph(
                    "<b>Legal basis:</b> Food Safety and Standards Act, 2006 — Sections 3(1)(zz)(iii) "
                    "& 26 (unsafe/adulterated food); Food Safety and Standards (Prohibition and "
                    "Restriction on Sales) Regulations, 2011 (substance-specific prohibitions).",
                    body_style,
                ))
                story.append(Paragraph(
                    "<b>Penalty (indicative):</b> Sale of food containing a prohibited or unsafe "
                    "substance is punishable under the Food Safety and Standards Act, 2006 (Sections "
                    "59, 63–66, depending on severity/injury).",
                    body_style,
                ))
                story.append(Spacer(1, 2 * mm))

    story.append(Spacer(1, 6 * mm))
    story.append(Paragraph(
        "DISCLAIMER: The legal citations and penalty figures above are indicative, compiled "
        "from publicly available summaries of the Legal Metrology Act 2009, the Packaged "
        "Commodities Rules 2011, and related food-labelling regulations, for decision-support "
        "and demonstration purposes. They are NOT a substitute for verification against the "
        "current, authoritative statutory text by a qualified legal/enforcement officer.",
        disclaimer_style,
    ))

    doc.build(story)
    return str(out_path)