"""Generate synthetic packaged-commodity label images to smoke-test the
OCR + rule engine pipeline without needing a real product photo.

Produces two images in tests/fixtures/:
  - compliant_label.png     — has all mandatory declarations, readable size
  - noncompliant_label.png  — missing MRP and customer care, tiny mfg date
"""
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

FIXTURES_DIR = Path(__file__).parent / "fixtures"
FIXTURES_DIR.mkdir(exist_ok=True)


def _font(size: int) -> ImageFont.FreeTypeFont:
    candidates = [
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    ]
    for c in candidates:
        if Path(c).exists():
            return ImageFont.truetype(c, size)
    return ImageFont.load_default()


def make_compliant_label():
    img = Image.new("RGB", (900, 1200), "white")
    draw = ImageDraw.Draw(img)

    lines = [
        (40, 40, "SUNRISE FOODS PVT. LTD.", 42, True),
        (40, 100, "Refined Sunflower Oil", 34, True),
        (40, 160, "Net Wt. 1 Litre (1000 ml)", 30, False),
        (40, 210, "Manufactured by: Sunrise Foods Pvt. Ltd.", 26, False),
        (40, 250, "Plot 12, MIDC Industrial Area, Pune, Maharashtra 411019", 24, False),
        (40, 300, "Mfg Date: 03/2026", 26, False),
        (40, 340, "Best Before: 9 months from Mfg Date", 24, False),
        (40, 400, "MRP Rs. 185.00 (Inclusive of all taxes)", 30, True),
        (40, 460, "Customer Care: 1800-123-4567", 26, False),
        (40, 500, "Email: care@sunrisefoods.example.com", 24, False),
        (40, 560, "Country of Origin: India", 24, False),
    ]
    for x, y, text, size, bold in lines:
        f = _font(size)
        draw.text((x, y), text, fill="black", font=f)

    path = FIXTURES_DIR / "compliant_label.png"
    img.save(path)
    return path


def make_noncompliant_label():
    img = Image.new("RGB", (900, 1200), "white")
    draw = ImageDraw.Draw(img)

    lines = [
        (40, 40, "GENERIC SNACKS CO.", 42, True),
        (40, 100, "Masala Peanuts", 34, True),
        (40, 160, "Net Wt. 200 g", 30, False),
        # Missing manufacturer address, MRP, and customer care on purpose.
        (40, 220, "mfg mar26", 9, False),  # present but tiny -> readability fail
    ]
    for x, y, text, size, bold in lines:
        f = _font(size)
        draw.text((x, y), text, fill="black", font=f)

    path = FIXTURES_DIR / "noncompliant_label.png"
    img.save(path)
    return path


if __name__ == "__main__":
    p1 = make_compliant_label()
    p2 = make_noncompliant_label()
    print(f"Wrote {p1}")
    print(f"Wrote {p2}")
