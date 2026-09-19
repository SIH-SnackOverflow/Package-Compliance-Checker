# Automated Package Compliance System — SIH26034

A working prototype for **SIH Problem Statement 26034**: a software system that scans
packaged-commodity labels and checks them for compliance with the **Legal Metrology
(Packaged Commodities) Rules, 2011**, built for the Ministry of Consumer Affairs, Food &
Public Distribution.

It's grown from a bare label-checker into a small end-to-end workflow platform: scan a
label → get a pass/fail breakdown, an ingredient safety screen, and a compliance score →
export a PDF report or an official-style Notice of Contravention → let an inspector
correct anything the model got wrong (feeding a labeled dataset back out) → open an
enforcement case and track it through to resolution → let a consumer verify the result
themselves with no login, via QR code.

There are **two interchangeable compliance engines**, switched with one setting
(`COMPLIANCE_ENGINE` in `backend/.env`) — see "Compliance engines" below:

- **`vision` (default)** — sends the label straight to a **Claude vision model**, which
  reads it and judges every declaration in one call. No local OCR, no model training.
  Needs an `ANTHROPIC_API_KEY`.
- **`ocr_rules`** — a fully local pipeline: OpenCV preprocessing + Tesseract OCR, then a
  regex-based rule engine. No API key or internet needed — useful as an offline demo
  fallback (unreliable venue wifi, or judges want to see it work with no external calls).

Both engines are checked against the exact same configurable rules file, and produce
identically-shaped results (same scoring, same PDF report, same dashboard) — you can
switch between them per-scan config without touching the rest of the app.

## What it does

- **Image upload & scanning** — drag-and-drop a label photo (JPG/PNG/WEBP/BMP), single
  or batch (a whole inspection sweep in one request, sharing a `batch_id`).
- **Configurable rule set, either engine reads it** — every mandatory declaration under
  Rule 6 (manufacturer address, net quantity, MRP + "inclusive of all taxes", mfg date,
  customer care, etc.) is defined once in a **YAML file**, not hardcoded logic. Edit
  `backend/app/rules/legal_metrology_rules.yaml` and re-scan — no restart needed. The
  vision engine turns this into the checklist it's prompted with; the OCR engine turns
  it into regexes.
- **Readability / font-size check** — flags declarations whose text is too small
  relative to the package to plausibly be read (a screening heuristic, not a calibrated
  mm measurement — see "Known limitations" below).
- **Value sanity checks** — net quantity against the Second Schedule's standard package
  sizes, MRP/date basic logical consistency — catches content that was read correctly
  but doesn't add up, not just missing declarations.
- **Ingredient safety screen** (food items) — a curated-keyword check for banned/
  restricted substances (e.g. Calcium Carbide), missing allergen ("Contains: ...")
  declarations, and additive/preservative (INS-number) format issues. A flagged banned
  substance overrides the score outright, the same way a missing major declaration does.
- **Compliance scoring & verdict** — weighted score (0–100) plus a `compliant` /
  `non_compliant` / `needs_review` status per scan.
- **PDF report & Notice of Contravention export** — one click from the scan result page;
  the Notice cites the specific legal section/penalty for each failed declaration and
  banned-substance flag.
- **Public, no-login verification** — every scan gets a QR code linking to a stripped-down
  verification page (verdict, score, checklist — no raw OCR dump, no inspector identity),
  suitable for a physical shelf-audit sticker.
- **Human-correction feedback loop** — an inspector can override any automated result
  (wrong pass/fail, wrong matched text) with a note; the scan's score/status recompute
  live, and every correction is kept as an append-only audit row pairing the model's
  original output with the human's label. `GET /api/scans/export-corrections.jsonl`
  dumps the whole history as JSONL — the seed of a real labeled dataset built from actual
  packaging photos, per the team's stated differentiator, without any extra tooling.
- **Enforcement case management** — open a case from any scan and track it from
  detection through resolution (`open → notice_issued → under_review → resolved /
  appealed / dismissed`), with assignment, due dates, and a full timestamped timeline of
  every change.
- **Repository & history** — every scan is stored with its image, extracted text, and
  per-rule results; searchable/filterable in the Scan History page; exportable as CSV.
- **Dashboard** — compliance breakdown, most common violations, scans-over-time trend
  with period-over-period deltas.
- **Role-based auth** — JWT login, `admin` / `inspector` / `viewer` roles; corrections and
  case management are gated to `admin`/`inspector`.

## Tech stack

- **Backend**: FastAPI, SQLAlchemy (SQLite by default), Anthropic SDK (Claude vision —
  primary engine), Tesseract OCR + OpenCV (`ocr_rules` fallback engine), PyYAML rule
  engine, ReportLab (PDF), `qrcode` (verification QR codes), JWT auth (`python-jose` +
  `passlib`).
- **Frontend**: React 19 + Vite, React Router, Recharts (dashboard charts), Axios.

## Project structure

```
backend/
  app/
    main.py                 # FastAPI app entrypoint
    core/                    config.py, database.py (incl. additive auto-migration), security.py
    models/                  db_models.py (SQLAlchemy), schemas.py (Pydantic)
    api/                     auth.py, scans.py, cases.py, dashboard.py, public.py, deps.py
    services/                vision_service.py (Claude vision engine),
                              ocr_service.py + rule_engine.py (OCR/regex engine),
                              value_checks.py (value sanity + ingredient safety screen),
                              report_service.py (PDF report + Notice of Contravention),
                              qr_service.py (verification QR codes)
    rules/
      legal_metrology_rules.yaml   # <- the configurable rule set, edit this
  tests/
    make_test_labels.py     # generates two synthetic label images to test with
    fixtures/                compliant_label.png, noncompliant_label.png
  seed_admin.py              # creates the first admin login
  requirements.txt

frontend/
  src/
    pages/                   Login, Dashboard, Scan, BatchScan, ScanResult, History,
                              Cases, CaseDetail, Verify (public, no-login)
    components/               Layout, StatusBadge, CaseStatusBadge, ProtectedRoute
    api/client.js             Axios client + all backend calls
    context/AuthContext.jsx
```

## Running it locally

### 1. Backend

```bash
cd backend
python -m venv venv
source venv/bin/activate        # Windows: venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env
```

Open `.env` and set `ANTHROPIC_API_KEY` (get one at
https://console.anthropic.com/settings/keys) — the default engine (`COMPLIANCE_ENGINE=vision`)
needs it. Without a key, either set it, or switch to the local fallback engine instead:

```
# backend/.env
COMPLIANCE_ENGINE=ocr_rules
```

If you use `ocr_rules`, you also need **Tesseract OCR** installed and on your PATH:
- Windows: install from https://github.com/UB-Mannheim/tesseract/wiki, then either add
  it to PATH or set `pytesseract.pytesseract.tesseract_cmd` in
  `app/services/ocr_service.py` to the install path (commonly
  `C:\Program Files\Tesseract-OCR\tesseract.exe`).
- macOS: `brew install tesseract`
- Linux: `sudo apt install tesseract-ocr`

Then bootstrap the first login and start the API:

```bash
python seed_admin.py            # creates admin / admin123
uvicorn app.main:app --reload --port 8000
```

API docs (Swagger) are then at http://localhost:8000/docs. New tables/columns (e.g. for
corrections and cases) are created automatically on startup — no manual migration step.

**Try it without a real label photo:** `python tests/make_test_labels.py` generates two
synthetic label images in `tests/fixtures/` (one fully compliant, one deliberately
missing several declarations) — good for a demo run or first sanity check.

**Demoing the QR verification feature on a stage/live audience:** `PUBLIC_BASE_URL`
defaults to `localhost`, which only resolves on the machine running the backend — a
phone in the audience scanning the QR code needs the machine's actual LAN IP instead,
e.g. `PUBLIC_BASE_URL=http://192.168.1.23:5173` in `backend/.env` (same network as the
phone; find the IP with `ipconfig` on Windows). Easy to forget until you're on stage.

### 2. Frontend

```bash
cd frontend
npm install
cp .env.example .env            # points the frontend at http://localhost:8000
npm run dev
```

Open http://localhost:5173, log in with `admin` / `admin123`, and either upload a real
label photo or one of the generated test fixtures.

**Change the default password** (or create a new admin and deactivate this one) before
using this beyond a local demo — `seed_admin.py` is a dev convenience, not a production
account-provisioning flow. Do this before any public demo, not just before real
deployment — `admin/admin123` on screen while presenting "role-based access control"
undercuts the pitch.

## Compliance engines

Set `COMPLIANCE_ENGINE` in `backend/.env`:

| | `vision` (default) | `ocr_rules` |
|---|---|---|
| How it reads the label | Claude vision model, one API call | Tesseract OCR (local) |
| How it checks declarations | Same model reasons about each rule directly | Regex match against OCR'd text |
| Needs | `ANTHROPIC_API_KEY`, internet | Tesseract installed, no internet |
| Typically more accurate on | Real photos — glare, curved surfaces, odd angles, handwriting-adjacent fonts | Clean, flat, well-lit labels |
| Cost per scan | Small API cost | Free |

Both write results into the exact same `Scan` / `DeclarationResult` tables, so the
dashboard, history, corrections, and PDF report all work identically regardless of which
engine produced a scan — useful if you demo with `vision` but want a `ocr_rules`
fallback ready in case the venue's wifi is unreliable.

## How the rule engine works (the differentiator)

`legal_metrology_rules.yaml` defines one entry per declaration:

```yaml
- id: mrp
  label: "Retail Sale Price (MRP), inclusive of all taxes"
  category: mandatory_declaration
  severity: major        # major rules can flip the compliant/non_compliant verdict
  mandatory: true         # false = conditional (e.g. country of origin, imports only)
  patterns:                # ocr_rules engine: rule passes if ANY of these regex match
    - '(?i)\bm\.?\s*r\.?\s*p\.?\b'
    - '(?i)max(?:imum)?\s*retail\s*price'
  context_patterns:        # if given, one of these must ALSO match (e.g. a currency amount)
    - '(?i)(?:rs\.?|inr|₹|rupees)\s*\d'
  hint: "..."             # shown to the user when the rule fails; also fed to the
                           # vision engine as guidance on what to look for
```

`id`, `label`, `severity`, `mandatory` and `hint` are used by **both** engines — the
vision engine turns them into its checklist prompt, the OCR engine turns `patterns` /
`context_patterns` into regex checks. So the team (or an enforcement official) can tune
what's checked, add new declaration types, or adjust severity **without touching Python
code**, regardless of which engine is active — useful both for iterating fast during
the hackathon and as a real differentiator versus a hardcoded checklist. Scoring weights
and the compliant-score threshold are also YAML-tunable (`scoring:` section).

## Human-correction feedback loop

Every declaration result on a scan can be corrected by an `admin`/`inspector` (pencil
icon on the checklist): flip a wrong pass/fail, fix the matched text, leave a note. The
scan's `compliance_score`/`status` are recomputed live from the corrected results — the
scan page shows "Originally scored X — corrected to Y" plus a per-scan correction
history table.

Every correction is also written to an append-only `corrections` table pairing the
engine's original output with the human's label — this is the actual mechanism behind
the team's stated "build our own labeled dataset from real packaging photos" strategy.
`GET /api/scans/export-corrections.jsonl` dumps the full history as JSON Lines, ready to
feed into a training/eval pipeline later without any extra tooling. Worth having as a
live talking point: this is what turns "we're just calling an API" into "we're
accumulating proprietary training data with every correction an inspector makes."

## Enforcement case management

A `Case` tracks one scan's violation from detection through resolution — deliberately
separate from the scan itself, since not every non-compliant scan needs formal
enforcement (a quick re-scan might just fix a bad photo), while another becomes a
multi-week case with a notice, an appeal, and a resolution.

Open a case from any scan's result page ("Open enforcement case"); it gets a status
(`open → notice_issued → under_review → resolved / appealed / dismissed`), an optional
assignee and due date, and every status/assignment change is logged as a timestamped
`CaseEvent` — the Cases page and case detail page show the full audit trail, not just
current state. Creating/updating a case is gated to `admin`/`inspector`; anyone signed in
can view.

## Known limitations (good "future work" talking points for judges)

- **Real-photo robustness is the single biggest open risk.** Everything built so far has
  been validated against clean synthetic labels and a handful of real photos — not a
  broad stress test with genuinely messy real product photos (glare, curved bottles,
  folded pouches, phone-camera angles). Do this before any live demo; it's the failure
  mode most likely to be visible in front of judges.
- **English/Hindi-only labels.** Legal Metrology Rule 9(4) actually permits declarations
  in *either* Hindi (Devanagari) or English — a large share of real Indian packaged
  goods, especially in Tier 2/3 markets, carry Hindi-only or regional-only text. This
  prototype currently reads/checks English text; a Hindi/regional-language check was
  scoped out deliberately for the hackathon build, not forgotten — worth a rehearsed
  answer if asked, and a natural v2 extension (the vision engine can already read
  Devanagari; it mainly needs the rule text and prompt updated).
- **No hallucination guard on the vision engine.** The schema forces `matched_text`
  alongside every `passed`, but nothing currently cross-checks that `matched_text`
  actually appears in the model's own `extracted_text` transcript. A cheap addition
  (fuzzy substring check, downgrade confidence on mismatch) would be a good
  responsible-AI talking point.
- **Single photo per scan.** Real packages often spread mandatory declarations across
  front/back/side panels; a one-photo scan can unfairly fail a compliant product whose
  MRP is simply on the other side. Multi-photo-per-scan is a natural next step.
- **Mobile/field capture isn't optimized.** An actual Legal Metrology/FSO inspector
  works from a phone in the field, not a laptop — the upload flow is a plain file input
  without a `capture` hint toward the device camera, and the UI hasn't been specifically
  checked at phone width.
- **Vision engine cost/latency scale with scan volume** — fine for a demo or moderate
  enforcement workload, but a very high-throughput national deployment would want
  `ocr_rules` as a first-pass filter with `vision` reserved for borderline/failed cases
  — and, longer-term, the corrections dataset above is exactly what would let a cheaper
  in-house model eventually replace some vision-API calls.
- **`ocr_rules` accuracy on real photos** varies with lighting, curvature, and glare —
  the preprocessing pipeline helps but isn't perfect. This is exactly why `vision` is the
  default engine; `ocr_rules` remains as a no-API-key, no-internet fallback.
- **Readability check is a proxy**, not a calibrated font-size-in-mm measurement (the
  actual rule ties minimum font size to package area). A production version would use a
  reference object or known package dimensions to calibrate pixels-to-mm.
- **`common_name` rule is intentionally weak in the `ocr_rules` engine** (matches almost
  any word) since there's no ground truth for "is this a real product name" without an
  external product catalog. The vision engine handles this one more sensibly since it's
  actually reasoning about the label, not just regex-matching.
- **SQLite** is fine for a hackathon demo; swap `DATABASE_URL` in
  `backend/app/core/config.py` for Postgres before any real deployment.
- **Auth** is JWT + bcrypt (solid for a prototype) but has no password-reset flow, rate
  limiting, or audit log yet, and the seeded `admin/admin123` account should be rotated
  before any demo or real use — add production hardening before real deployment.
- **No automated test suite yet** — testing so far has been manual/scripted (fixture
  images, direct API calls, Playwright runs) rather than a checked-in `pytest` suite. The
  fixtures already exist; wiring them into `pytest` would be a quick credibility boost.
