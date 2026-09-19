import { useEffect, useState } from "react";
import { useParams } from "react-router-dom";
import { ShieldCheck, CheckCircle2, XCircle, AlertTriangle, Loader2 } from "lucide-react";
import StatusBadge from "../components/StatusBadge";
import { fetchPublicVerification, publicVerificationImageUrl } from "../api/client";

// Standalone page — deliberately outside <Layout> and ProtectedRoute. Anyone
// who scans a scan's QR code lands here signed out, so this must render (and
// fetch) without an auth token. See publicApi in api/client.js.

const VERDICT_COLOR = {
  compliant: "var(--status-good-text)",
  non_compliant: "var(--status-critical-text)",
  needs_review: "var(--status-warning-text)",
};

export default function Verify() {
  const { token } = useParams();
  const [data, setData] = useState(null);
  const [error, setError] = useState("");
  const [imageOk, setImageOk] = useState(true);

  useEffect(() => {
    fetchPublicVerification(token)
      .then(setData)
      .catch((err) => {
        setError(
          err?.response?.status === 404
            ? "This verification link is invalid or has expired."
            : "Could not load this verification record."
        );
      });
  }, [token]);

  return (
    <div className="verify-page">
      <div className="verify-card">
        <div className="verify-brand">
          <ShieldCheck size={16} />
          Legal Metrology Compliance Verification
        </div>

        {error && (
          <div className="alert alert-error">
            <AlertTriangle size={16} />
            <span>{error}</span>
          </div>
        )}

        {!error && !data && (
          <div className="page-loading" style={{ padding: "24px 0" }}>
            <Loader2 size={18} className="spin-icon" />
            Loading…
          </div>
        )}

        {data && (
          <>
            <img
              src={publicVerificationImageUrl(token)}
              alt={data.product_name || "Scanned label"}
              style={{
                width: "100%",
                maxHeight: 260,
                objectFit: "contain",
                borderRadius: "var(--radius-sm)",
                border: "1px solid var(--border)",
                background: "var(--surface-sunken)",
                display: imageOk ? "block" : "none",
                marginBottom: 16,
              }}
              onError={() => setImageOk(false)}
            />

            <h1 style={{ fontSize: 18, marginBottom: 4 }}>
              {data.product_name || "Scanned product label"}
            </h1>
            <p className="text-muted text-small" style={{ marginBottom: 14 }}>
              Verified {new Date(data.created_at).toLocaleString()} · Ruleset v{data.ruleset_version}
            </p>

            <div style={{ display: "flex", alignItems: "center", gap: 14, marginBottom: 18 }}>
              <StatusBadge status={data.status} />
              <span
                style={{
                  fontSize: 22,
                  fontWeight: 800,
                  color: VERDICT_COLOR[data.status] || "var(--text-primary)",
                  fontVariantNumeric: "tabular-nums",
                }}
              >
                {data.compliance_score}
                <span style={{ fontSize: 12, fontWeight: 600, color: "var(--text-muted)" }}> / 100</span>
              </span>
            </div>

            {data.declaration_results.some((r) => r.category === "safety_alert" && !r.passed) && (
              <div className="alert alert-error" style={{ marginBottom: 14 }}>
                <AlertTriangle size={16} />
                <span>
                  Banned/restricted substance keyword(s) flagged:{" "}
                  {data.declaration_results
                    .filter((r) => r.category === "safety_alert" && !r.passed)
                    .map((r) => r.rule_label.replace(/^Banned\/restricted substance screen — /, ""))
                    .join(", ")}
                  .
                </span>
              </div>
            )}

            {data.declaration_results.length > 0 && (
              <div className="table-wrap">
                <table className="table">
                  <thead>
                    <tr>
                      <th>Check</th>
                      <th>Result</th>
                    </tr>
                  </thead>
                  <tbody>
                    {data.declaration_results.map((r, i) => (
                      <tr key={i}>
                        <td className="text-small">{r.rule_label}</td>
                        <td>
                          <span className={`pill ${r.passed ? "pill-pass" : "pill-fail"}`}>
                            {r.passed ? <CheckCircle2 size={12} /> : <XCircle size={12} />}
                            {r.passed ? "Pass" : "Fail"}
                          </span>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}

            <p className="text-muted text-small" style={{ marginTop: 18 }}>
              This is an automated screening result generated under the Legal Metrology Act, 2009
              and the Packaged Commodities Rules, 2011. It is not a substitute for an official
              inspection finding.
            </p>
          </>
        )}
      </div>
    </div>
  );
}
