import { Fragment, useEffect, useState } from "react";
import { useParams, useNavigate, Link } from "react-router-dom";
import {
  Download,
  AlertCircle,
  AlertTriangle,
  CheckCircle2,
  XCircle,
  ArrowLeft,
  Loader2,
  Scale,
  QrCode,
  Eye,
  EyeOff,
  Pencil,
  X,
  Check,
  FolderPlus,
  FileJson,
  Printer,
  History as HistoryIcon,
} from "lucide-react";
import Layout from "../components/Layout";
import StatusBadge from "../components/StatusBadge";
import { useAuth } from "../context/AuthContext";
import {
  getScan,
  fetchScanImageBlob,
  downloadReport,
  downloadNotice,
  publicVerificationQrUrl,
  correctDeclaration,
  fetchCorrections,
  downloadCorrectionsDataset,
  fetchUsers,
  createCase,
} from "../api/client";

const CAN_MANAGE_ROLES = new Set(["admin", "inspector"]);

const ZONE_BOX = {
  top_left: { left: 2, top: 2, width: 30, height: 30 },
  top_center: { left: 35, top: 2, width: 30, height: 30 },
  top_right: { left: 68, top: 2, width: 30, height: 30 },
  middle_left: { left: 2, top: 35, width: 30, height: 30 },
  center: { left: 35, top: 35, width: 30, height: 30 },
  middle_right: { left: 68, top: 35, width: 30, height: 30 },
  bottom_left: { left: 2, top: 68, width: 30, height: 30 },
  bottom_center: { left: 35, top: 68, width: 30, height: 30 },
  bottom_right: { left: 68, top: 68, width: 30, height: 30 },
};

const VERDICT = {
  compliant: {
    Icon: CheckCircle2,
    bg: "var(--status-good-bg)",
    color: "var(--status-good-text)",
    ring: "var(--status-good-text)",
    label: "Compliant",
  },
  non_compliant: {
    Icon: XCircle,
    bg: "var(--status-critical-bg)",
    color: "var(--status-critical-text)",
    ring: "var(--status-critical-text)",
    label: "Non-Compliant",
  },
  needs_review: {
    Icon: AlertTriangle,
    bg: "var(--status-warning-bg)",
    color: "var(--status-warning-text)",
    ring: "var(--status-warning-text)",
    label: "Needs Review",
  },
};

function ScoreRing({ score, status }) {
  const cfg = VERDICT[status] || VERDICT.needs_review;
  const r = 40;
  const c = 2 * Math.PI * r;
  const pct = Math.max(0, Math.min(100, score)) / 100;
  const offset = c * (1 - pct);
  return (
    <div className="score-ring-wrap">
      <svg width="92" height="92" viewBox="0 0 92 92">
        <circle cx="46" cy="46" r={r} fill="none" stroke="var(--border)" strokeWidth="8" />
        <circle
          cx="46"
          cy="46"
          r={r}
          fill="none"
          stroke={cfg.ring}
          strokeWidth="8"
          strokeLinecap="round"
          strokeDasharray={c}
          strokeDashoffset={offset}
          style={{ transition: "stroke-dashoffset 0.6s cubic-bezier(0.16,1,0.3,1)" }}
        />
      </svg>
      <div className="score-ring-value">
        <span className="num">{score}</span>
        <span className="denom">/ 100</span>
      </div>
    </div>
  );
}

export default function ScanResult() {
  const { scanId } = useParams();
  const navigate = useNavigate();
  const { user } = useAuth();
  const canManage = CAN_MANAGE_ROLES.has(user?.role);

  const [scan, setScan] = useState(null);
  const [imageUrl, setImageUrl] = useState(null);
  const [error, setError] = useState("");
  const [downloading, setDownloading] = useState(false);
  const [generatingNotice, setGeneratingNotice] = useState(false);
  const [hoveredRuleId, setHoveredRuleId] = useState(null);
  const [showOverlay, setShowOverlay] = useState(true);

  // Human-correction feedback loop
  const [corrections, setCorrections] = useState([]);
  const [correctingId, setCorrectingId] = useState(null);
  const [draftPassed, setDraftPassed] = useState(true);
  const [draftMatchedText, setDraftMatchedText] = useState("");
  const [draftNote, setDraftNote] = useState("");
  const [savingCorrection, setSavingCorrection] = useState(false);
  const [correctionError, setCorrectionError] = useState("");
  const [exportingDataset, setExportingDataset] = useState(false);

  // Enforcement case management
  const [showCaseForm, setShowCaseForm] = useState(false);
  const [users, setUsers] = useState([]);
  const [caseAssignee, setCaseAssignee] = useState("");
  const [caseDueDate, setCaseDueDate] = useState("");
  const [caseNote, setCaseNote] = useState("");
  const [caseCreating, setCaseCreating] = useState(false);
  const [caseError, setCaseError] = useState("");

  useEffect(() => {
    getScan(scanId)
      .then(setScan)
      .catch(() => setError("Could not load this scan."));
    fetchCorrections(scanId)
      .then(setCorrections)
      .catch(() => {});
  }, [scanId]);

  useEffect(() => {
    let objectUrl = null;
    fetchScanImageBlob(scanId)
      .then((url) => {
        objectUrl = url;
        setImageUrl(url);
      })
      .catch(() => {});
    return () => {
      if (objectUrl) URL.revokeObjectURL(objectUrl);
    };
  }, [scanId]);

  async function handleDownloadReport() {
    setDownloading(true);
    try {
      const blob = await downloadReport(scanId);
      const url = window.URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = `compliance-report-${scanId}.pdf`;
      document.body.appendChild(a);
      a.click();
      a.remove();
      window.URL.revokeObjectURL(url);
    } catch {
      setError("Could not generate the PDF report.");
    } finally {
      setDownloading(false);
    }
  }

  async function handleDownloadNotice() {
    setGeneratingNotice(true);
    try {
      const blob = await downloadNotice(scanId);
      const url = window.URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = `notice-of-contravention-${scanId}.pdf`;
      document.body.appendChild(a);
      a.click();
      a.remove();
      window.URL.revokeObjectURL(url);
    } catch {
      setError("Could not generate the Notice of Contravention.");
    } finally {
      setGeneratingNotice(false);
    }
  }

  function openCorrection(r) {
    setCorrectionError("");
    setCorrectingId(r.rule_id);
    setDraftPassed(r.passed);
    setDraftMatchedText(r.matched_text || "");
    setDraftNote("");
  }

  function closeCorrection() {
    setCorrectingId(null);
    setCorrectionError("");
  }

  async function submitCorrection(ruleId) {
    setSavingCorrection(true);
    setCorrectionError("");
    try {
      const updated = await correctDeclaration(scanId, ruleId, {
        passed: draftPassed,
        matchedText: draftMatchedText.trim() || null,
        note: draftNote.trim() || null,
      });
      setScan(updated);
      fetchCorrections(scanId).then(setCorrections).catch(() => {});
      setCorrectingId(null);
    } catch {
      setCorrectionError("Could not save this correction. Try again.");
    } finally {
      setSavingCorrection(false);
    }
  }

  async function handleExportDataset() {
    setExportingDataset(true);
    try {
      const blob = await downloadCorrectionsDataset();
      const url = window.URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = "corrections-dataset.jsonl";
      document.body.appendChild(a);
      a.click();
      a.remove();
      window.URL.revokeObjectURL(url);
    } catch {
      setCorrectionError("Could not export the corrections dataset.");
    } finally {
      setExportingDataset(false);
    }
  }

  async function openCaseForm() {
    setShowCaseForm(true);
    setCaseError("");
    if (users.length === 0) {
      try {
        setUsers(await fetchUsers());
      } catch {}
    }
  }

  async function submitCase() {
    setCaseCreating(true);
    setCaseError("");
    try {
      const created = await createCase({
        scan_id: scanId,
        assigned_to: caseAssignee || null,
        due_date: caseDueDate ? new Date(caseDueDate).toISOString() : null,
        note: caseNote.trim() || null,
      });
      navigate(`/cases/${created.id}`);
    } catch {
      setCaseError("Could not open an enforcement case for this scan.");
      setCaseCreating(false);
    }
  }

  if (error) {
    return (
      <Layout>
        <div className="alert alert-error">
          <AlertCircle size={16} />
          <span>{error}</span>
        </div>
        <Link to="/history" className="btn btn-ghost">
          <ArrowLeft size={14} /> Back to history
        </Link>
      </Layout>
    );
  }

  if (!scan) {
    return (
      <Layout>
        <div className="page-loading">
          <Loader2 size={18} className="spin-icon" />
          Loading scan…
        </div>
      </Layout>
    );
  }

  const declarations = scan.declaration_results.filter((r) => r.category === "mandatory_declaration");
  const readability = scan.declaration_results.filter((r) => r.category === "readability");
  const valueChecks = scan.declaration_results.filter((r) => r.category === "value_validation");
  const safetyAlerts = scan.declaration_results.filter((r) => r.category === "safety_alert");
  const failedSafetyAlerts = safetyAlerts.filter((r) => !r.passed);
  const failedMajor = declarations.filter((r) => !r.passed && r.severity === "major");
  const overlayItems = declarations.filter(
    (r) => r.passed && (r.bbox_width != null || r.approx_location)
  );
  const verdict = VERDICT[scan.status] || VERDICT.needs_review;
  const VerdictIcon = verdict.Icon;
  const wasCorrected = scan.original_compliance_score != null;

  function ResultActionsCell(r) {
    if (!canManage) return null;
    return (
      <td style={{ whiteSpace: "nowrap" }}>
        <button
          className="btn btn-ghost btn-sm btn-icon"
          onClick={() => (correctingId === r.rule_id ? closeCorrection() : openCorrection(r))}
          title="Correct this result"
          aria-label={`Correct ${r.rule_label}`}
        >
          {correctingId === r.rule_id ? <X size={14} /> : <Pencil size={14} />}
        </button>
      </td>
    );
  }

  function CorrectionEditorRow(r, colSpan) {
    if (correctingId !== r.rule_id) return null;
    return (
      <tr className="correction-row">
        <td colSpan={colSpan}>
          <div className="correction-form">
            <div className="correction-form-row">
              <span className="text-small text-muted" style={{ fontWeight: 700 }}>
                Correct: {r.rule_label}
              </span>
            </div>
            <div className="correction-form-row">
              <label className="text-small" style={{ display: "flex", alignItems: "center", gap: 6 }}>
                <input
                  type="radio"
                  name={`passed-${r.rule_id}`}
                  checked={draftPassed === true}
                  onChange={() => setDraftPassed(true)}
                />
                Pass
              </label>
              <label className="text-small" style={{ display: "flex", alignItems: "center", gap: 6 }}>
                <input
                  type="radio"
                  name={`passed-${r.rule_id}`}
                  checked={draftPassed === false}
                  onChange={() => setDraftPassed(false)}
                />
                Fail
              </label>
            </div>
            <input
              type="text"
              placeholder="Matched text on the label (optional)"
              value={draftMatchedText}
              onChange={(e) => setDraftMatchedText(e.target.value)}
            />
            <textarea
              rows={2}
              placeholder="Why is the automated result wrong? (optional, kept in the audit trail)"
              value={draftNote}
              onChange={(e) => setDraftNote(e.target.value)}
            />
            {correctionError && (
              <div className="alert alert-error" style={{ margin: 0 }}>
                <AlertCircle size={14} />
                <span className="text-small">{correctionError}</span>
              </div>
            )}
            <div className="correction-form-row">
              <button
                className="btn btn-primary btn-sm"
                onClick={() => submitCorrection(r.rule_id)}
                disabled={savingCorrection}
              >
                {savingCorrection ? <span className="spinner" /> : <Check size={13} />}
                Save correction
              </button>
              <button className="btn btn-ghost btn-sm" onClick={closeCorrection} disabled={savingCorrection}>
                Cancel
              </button>
            </div>
          </div>
        </td>
      </tr>
    );
  }

  return (
    <Layout>
      {/* Official Inspection Dossier Print-Only Header */}
      <div className="dossier-print-header" style={{ display: "none" }}>
        <div style={{ display: "flex", justifyContent: "space-between", borderBottom: "2px solid #000", paddingBottom: 10, marginBottom: 14 }}>
          <div>
            <h2 style={{ margin: 0, fontSize: 18 }}>DEPARTMENT OF CONSUMER AFFAIRS</h2>
            <div style={{ fontSize: 11, color: "#333" }}>LEGAL METROLOGY DIVISION · DIGITAL INSPECTION DOSSIER</div>
          </div>
          <div style={{ textAlign: "right", fontSize: 11 }}>
            <div><b>Inspection ID:</b> LL-{scan.id.slice(0, 8).toUpperCase()}</div>
            <div><b>Inspector:</b> {user?.full_name || user?.username || "Authorized Officer"}</div>
            <div><b>Date:</b> {new Date(scan.created_at).toLocaleDateString("en-IN")}</div>
          </div>
        </div>
      </div>

      <Link to="/history" className="btn btn-ghost btn-sm" style={{ marginBottom: 14 }}>
        <ArrowLeft size={13} /> Back to history
      </Link>

      <div className="page-header">
        <div>
          <h1>{scan.product_name || scan.image_filename}</h1>
          <p className="text-muted">
            Scanned {new Date(scan.created_at).toLocaleString()} · Ruleset v{scan.ruleset_version}
            {typeof scan.ocr_confidence === "number" && (
              <>
                {" · "}
                <span
                  style={
                    scan.ocr_confidence < 40
                      ? { color: "var(--status-warning-text)", fontWeight: 700 }
                      : undefined
                  }
                >
                  {Math.round(scan.ocr_confidence)}% extraction confidence
                </span>
              </>
            )}
          </p>
        </div>
        <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
          {canManage && (
            <button className="btn btn-ghost" onClick={() => (showCaseForm ? setShowCaseForm(false) : openCaseForm())}>
              <FolderPlus size={15} />
              {showCaseForm ? "Cancel case" : "Open enforcement case"}
            </button>
          )}
          <button className="btn btn-ghost" onClick={() => window.print()}>
            <Printer size={15} /> Print Dossier
          </button>
          {(failedMajor.length > 0 || failedSafetyAlerts.length > 0) && (
            <button className="btn btn-ghost" onClick={handleDownloadNotice} disabled={generatingNotice}>
              {generatingNotice ? <span className="spinner" /> : <Scale size={15} />}
              {generatingNotice ? "Generating…" : "Notice of Contravention"}
            </button>
          )}
          <button className="btn btn-primary" onClick={handleDownloadReport} disabled={downloading}>
            {downloading ? <span className="spinner" /> : <Download size={15} />}
            {downloading ? "Generating…" : "Download PDF report"}
          </button>
        </div>
      </div>

      {showCaseForm && (
        <div className="card">
          <h2>Open an enforcement case</h2>
          <p className="text-muted text-small">
            Tracks this scan's violation from detection through to resolution — status changes,
            assignment, and notes are all logged with a timestamp.
          </p>
          <div className="correction-form" style={{ maxWidth: 480 }}>
            <div className="field">
              Assign to
              <select className="select" value={caseAssignee} onChange={(e) => setCaseAssignee(e.target.value)}>
                <option value="">Unassigned</option>
                {users.map((u) => (
                  <option key={u.id} value={u.id}>
                    {u.full_name || u.username} ({u.role})
                  </option>
                ))}
              </select>
            </div>
            <div className="field">
              Due date
              <input
                type="date"
                className="correction-form-input"
                value={caseDueDate}
                onChange={(e) => setCaseDueDate(e.target.value)}
                style={{
                  padding: "9px 12px",
                  border: "1.5px solid var(--border)",
                  borderRadius: "var(--radius-sm)",
                  fontFamily: "inherit",
                  background: "var(--surface)",
                  color: "var(--text-primary)",
                }}
              />
            </div>
            <div className="field">
              Opening note (optional)
              <textarea rows={2} value={caseNote} onChange={(e) => setCaseNote(e.target.value)} />
            </div>
            {caseError && (
              <div className="alert alert-error">
                <AlertCircle size={14} />
                <span className="text-small">{caseError}</span>
              </div>
            )}
            <div className="correction-form-row">
              <button className="btn btn-primary btn-sm" onClick={submitCase} disabled={caseCreating}>
                {caseCreating ? <span className="spinner" /> : <FolderPlus size={13} />}
                Create case
              </button>
            </div>
          </div>
        </div>
      )}

      <div className="result-grid">
        <div className="card">
          <div className="result-image-wrap">
            {imageUrl ? (
              <img src={imageUrl} alt={scan.image_filename} className="result-image" />
            ) : (
              <div className="skeleton" style={{ height: 220 }} />
            )}
            {imageUrl && showOverlay && (
              <div className="overlay-layer">
                {overlayItems.map((r) => {
                  const box =
                    r.bbox_width != null
                      ? {
                          left: r.bbox_left * 100,
                          top: r.bbox_top * 100,
                          width: r.bbox_width * 100,
                          height: r.bbox_height * 100,
                        }
                      : ZONE_BOX[r.approx_location];
                  if (!box) return null;
                  const isActive = hoveredRuleId === r.rule_id;
                  return (
                    <div
                      key={r.rule_id}
                      className={`overlay-box ${isActive ? "overlay-active" : ""}`}
                      style={{
                        left: `${box.left}%`,
                        top: `${box.top}%`,
                        width: `${box.width}%`,
                        height: `${box.height}%`,
                      }}
                      onMouseEnter={() => setHoveredRuleId(r.rule_id)}
                      onMouseLeave={() => setHoveredRuleId(null)}
                      title={`${r.rule_label}: ${r.matched_text || "Detected"}`}
                    >
                      <span className="overlay-pill-tag">
                        {r.rule_label.split(" ")[0]}
                      </span>
                    </div>
                  );
                })}
              </div>
            )}
          </div>
          {overlayItems.length > 0 && (
            <div className="overlay-toggle-row">
              <button
                className="btn btn-ghost btn-sm"
                onClick={() => setShowOverlay((v) => !v)}
                style={{ marginRight: "auto" }}
              >
                {showOverlay ? <EyeOff size={13} /> : <Eye size={13} />}
                {showOverlay ? "Hide" : "Show"} declaration map
              </button>
              <span>
                <span className="overlay-legend-dot" style={{ background: "#b75a3c" }} />
                PDP visualizer active (hover synchronized)
              </span>
            </div>
          )}
        </div>

        <div className="card">
          <div className="result-summary">
            <div style={{ display: "flex", alignItems: "center", gap: 14 }}>
              <span
                className="verdict-icon-chip"
                style={{ background: verdict.bg, color: verdict.color }}
              >
                <VerdictIcon size={22} strokeWidth={2.25} />
              </span>
              <StatusBadge status={scan.status} />
            </div>
            <ScoreRing score={scan.compliance_score} status={scan.status} />
          </div>

          {wasCorrected && (
            <p className="text-muted text-small" style={{ marginTop: -8, marginBottom: 12 }}>
              Originally scored {scan.original_compliance_score} (
              {(VERDICT[scan.original_status] || {}).label || scan.original_status}) — corrected to{" "}
              {scan.compliance_score} after {corrections.length} inspector correction
              {corrections.length === 1 ? "" : "s"}.
            </p>
          )}

          {failedSafetyAlerts.length > 0 && (
            <div className="alert alert-error">
              <AlertTriangle size={16} />
              <span>
                Banned/restricted substance{failedSafetyAlerts.length > 1 ? "s" : ""} flagged:{" "}
                {failedSafetyAlerts.map((r) => r.matched_text || r.rule_label).join(", ")} — see
                Ingredient safety screen below.
              </span>
            </div>
          )}
          {failedMajor.length > 0 && (
            <div className="alert alert-error">
              <AlertCircle size={16} />
              <span>
                {failedMajor.length} mandatory declaration{failedMajor.length > 1 ? "s" : ""}{" "}
                missing or non-compliant.
              </span>
            </div>
          )}
          {scan.status === "needs_review" && failedMajor.length === 0 && (
            <div className="alert alert-warning">
              <AlertTriangle size={16} />
              <span>
                OCR confidence or borderline score — recommend manual review of this label.
              </span>
            </div>
          )}
          {scan.status === "compliant" && (
            <div className="alert alert-success">
              <CheckCircle2 size={16} />
              <span>All mandatory declarations detected.</span>
            </div>
          )}

          {scan.verification_token && (
            <div className="qr-panel" style={{ marginTop: 16, paddingTop: 16, borderTop: "1px solid var(--border)" }}>
              <img src={publicVerificationQrUrl(scan.verification_token)} alt="Public verification QR code" />
              <div className="qr-panel-text">
                <div style={{ display: "flex", alignItems: "center", gap: 6, fontWeight: 700, fontSize: 13 }}>
                  <QrCode size={14} /> Public verification
                </div>
                <p className="text-muted text-small" style={{ margin: "4px 0 0" }}>
                  Anyone can scan this to see the compliance outcome — no login required. Useful
                  for a physical inspection tag or a shelf audit sticker.
                </p>
                <span className="qr-panel-url">
                  /verify/{scan.verification_token}
                </span>
              </div>
            </div>
          )}
        </div>
      </div>

      <div className="card">
        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: 8 }}>
          <h2 style={{ margin: 0 }}>Declaration checklist</h2>
          {canManage && (
            <button className="btn btn-ghost btn-sm" onClick={handleExportDataset} disabled={exportingDataset}>
              {exportingDataset ? <span className="spinner" /> : <FileJson size={13} />}
              Export corrections dataset
            </button>
          )}
        </div>
        <div className="table-wrap">
          <table className="table">
            <thead>
              <tr>
                <th>Check</th>
                <th>Severity</th>
                <th>Result</th>
                <th>Detail</th>
                {canManage && <th></th>}
              </tr>
            </thead>
            <tbody>
              {declarations.map((r) => (
                <Fragment key={r.rule_id}>
                  <tr
                    className={`checklist-row-hoverable ${hoveredRuleId === r.rule_id ? "row-active" : ""}`}
                    onMouseEnter={() => setHoveredRuleId(r.rule_id)}
                    onMouseLeave={() => setHoveredRuleId(null)}
                  >
                    <td>{r.rule_label}</td>
                    <td className="text-muted text-small">{r.severity}</td>
                    <td>
                      <span className={`pill ${r.passed ? "pill-pass" : "pill-fail"}`}>
                        {r.passed ? <CheckCircle2 size={12} /> : <XCircle size={12} />}
                        {r.passed ? "Pass" : "Fail"}
                      </span>
                      {r.corrected && <span className="badge badge-corrected" style={{ marginLeft: 6 }}>Corrected</span>}
                    </td>
                    <td className="text-small">{r.detail || r.matched_text || "—"}</td>
                    {ResultActionsCell(r)}
                  </tr>
                  {CorrectionEditorRow(r, canManage ? 5 : 4)}
                </Fragment>
              ))}
            </tbody>
          </table>
        </div>
      </div>

      {safetyAlerts.length > 0 && (
        <div className="card" style={failedSafetyAlerts.length > 0 ? { borderColor: "var(--status-critical-text)" } : undefined}>
          <h2>Ingredient safety screen (FSSAI 35+ Restricted List)</h2>
          <p className="text-muted text-small">
            Keyword screen of the extracted label text against substances banned
            or restricted in packaged food under Indian food-safety regulations (FSS Act 2006).
          </p>
          <div className="table-wrap">
            <table className="table">
              <thead>
                <tr>
                  <th>Substance</th>
                  <th>Result</th>
                  <th>Detail</th>
                  {canManage && <th></th>}
                </tr>
              </thead>
              <tbody>
                {safetyAlerts.map((r) => (
                  <Fragment key={r.rule_id}>
                    <tr>
                      <td>{r.matched_text || r.rule_label}</td>
                      <td>
                        <span className={`pill ${r.passed ? "pill-pass" : "pill-fail"}`}>
                          {r.passed ? <CheckCircle2 size={12} /> : <XCircle size={12} />}
                          {r.passed ? "Clear" : "Flagged"}
                        </span>
                        {r.corrected && <span className="badge badge-corrected" style={{ marginLeft: 6 }}>Corrected</span>}
                      </td>
                      <td className="text-small">{r.detail || "—"}</td>
                      {ResultActionsCell(r)}
                    </tr>
                    {CorrectionEditorRow(r, canManage ? 4 : 3)}
                  </Fragment>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {valueChecks.length > 0 && (
        <div className="card">
          <h2>Value sanity & format checks</h2>
          <p className="text-muted text-small">
            Cross-checks the extracted quantity, Schedule II standard pack sizes, Rule 13 sub-threshold units,
            prohibited count qualifiers, and MRP sanity.
          </p>
          <div className="table-wrap">
            <table className="table">
              <thead>
                <tr>
                  <th>Check</th>
                  <th>Result</th>
                  <th>Detail</th>
                  {canManage && <th></th>}
                </tr>
              </thead>
              <tbody>
                {valueChecks.map((r) => (
                  <Fragment key={r.rule_id}>
                    <tr>
                      <td>{r.rule_label}</td>
                      <td>
                        <span className={`pill ${r.passed ? "pill-pass" : "pill-fail"}`}>
                          {r.passed ? <CheckCircle2 size={12} /> : <XCircle size={12} />}
                          {r.passed ? "OK" : "Flagged"}
                        </span>
                        {r.corrected && <span className="badge badge-corrected" style={{ marginLeft: 6 }}>Corrected</span>}
                      </td>
                      <td className="text-small">{r.detail || "—"}</td>
                      {ResultActionsCell(r)}
                    </tr>
                    {CorrectionEditorRow(r, canManage ? 4 : 3)}
                  </Fragment>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {readability.length > 0 && (
        <div className="card">
          <h2>Readability & typography check</h2>
          <p className="text-muted text-small">
            Estimated from declaration bounding boxes relative to package display area and Rule 8 numeral aspect ratio.
          </p>
          <div className="table-wrap">
            <table className="table">
              <thead>
                <tr>
                  <th>Check</th>
                  <th>Result</th>
                  <th>Detail</th>
                  {canManage && <th></th>}
                </tr>
              </thead>
              <tbody>
                {readability.map((r) => (
                  <Fragment key={r.rule_id}>
                    <tr>
                      <td>{r.rule_label.replace(" — text size/readability", "")}</td>
                      <td>
                        <span className={`pill ${r.passed ? "pill-pass" : "pill-fail"}`}>
                          {r.passed ? <CheckCircle2 size={12} /> : <XCircle size={12} />}
                          {r.passed ? "Readable" : "Too small"}
                        </span>
                        {r.corrected && <span className="badge badge-corrected" style={{ marginLeft: 6 }}>Corrected</span>}
                      </td>
                      <td className="text-small">{r.detail || "—"}</td>
                      {ResultActionsCell(r)}
                    </tr>
                    {CorrectionEditorRow(r, canManage ? 4 : 3)}
                  </Fragment>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {corrections.length > 0 && (
        <div className="card">
          <h2 style={{ display: "flex", alignItems: "center", gap: 8 }}>
            <HistoryIcon size={17} /> Correction history
          </h2>
          <div className="table-wrap">
            <table className="table">
              <thead>
                <tr>
                  <th>Check</th>
                  <th>Change</th>
                  <th>Note</th>
                  <th>By</th>
                  <th>When</th>
                </tr>
              </thead>
              <tbody>
                {corrections.map((c) => (
                  <tr key={c.id}>
                    <td>{c.rule_label}</td>
                    <td className="text-small">
                      {c.original_passed ? "Pass" : "Fail"} → {c.corrected_passed ? "Pass" : "Fail"}
                    </td>
                    <td className="text-small">{c.note || "—"}</td>
                    <td className="text-small text-muted">{c.corrected_by_username || "—"}</td>
                    <td className="text-small text-muted">{new Date(c.created_at).toLocaleString()}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}

      <div className="card">
        <h2>Extracted label text</h2>
        <pre className="ocr-dump">{scan.raw_ocr_text || "No text extracted."}</pre>
      </div>
    </Layout>
  );
}