import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { Inbox, AlertTriangle, ArrowRight, Trash2, X, Download } from "lucide-react";
import Layout from "../components/Layout";
import StatusBadge from "../components/StatusBadge";
import { listScans, deleteScan, downloadScansCsv } from "../api/client";
import { useAuth } from "../context/AuthContext";

const CAN_DELETE_ROLES = new Set(["admin", "inspector"]);

export default function History() {
  const { user } = useAuth();
  const [scans, setScans] = useState([]);
  const [statusFilter, setStatusFilter] = useState("");
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(true);
  const [confirmingId, setConfirmingId] = useState(null);
  const [deletingId, setDeletingId] = useState(null);
  const [exporting, setExporting] = useState(false);

  const canDelete = CAN_DELETE_ROLES.has(user?.role);

  async function handleExportCsv() {
    setExporting(true);
    try {
      const blob = await downloadScansCsv(statusFilter ? { status_filter: statusFilter } : {});
      const url = window.URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = "compliance-scans.csv";
      document.body.appendChild(a);
      a.click();
      a.remove();
      window.URL.revokeObjectURL(url);
    } catch {
      setError("Could not export scan history as CSV.");
    } finally {
      setExporting(false);
    }
  }

  useEffect(() => {
    setLoading(true);
    listScans(statusFilter ? { status_filter: statusFilter } : {})
      .then(setScans)
      .catch(() => setError("Could not load scan history."))
      .finally(() => setLoading(false));
  }, [statusFilter]);

  async function handleDelete(id) {
    setDeletingId(id);
    try {
      await deleteScan(id);
      setScans((prev) => prev.filter((s) => s.id !== id));
    } catch {
      setError("Could not delete this scan. Try again.");
    } finally {
      setDeletingId(null);
      setConfirmingId(null);
    }
  }

  return (
    <Layout>
      <div className="page-header">
        <div>
          <h1>Scan history</h1>
          <p className="text-muted">Repository of previously scanned products and their compliance outcome.</p>
        </div>
        <div style={{ display: "flex", gap: 8 }}>
          <select value={statusFilter} onChange={(e) => setStatusFilter(e.target.value)} className="select">
            <option value="">All statuses</option>
            <option value="compliant">Compliant</option>
            <option value="non_compliant">Non-compliant</option>
            <option value="needs_review">Needs review</option>
          </select>
          <button className="btn btn-ghost btn-sm" onClick={handleExportCsv} disabled={exporting || scans.length === 0}>
            {exporting ? <span className="spinner" /> : <Download size={13} />}
            Export CSV
          </button>
        </div>
      </div>

      {error && (
        <div className="alert alert-error">
          <AlertTriangle size={16} />
          <span>{error}</span>
        </div>
      )}

      <div className="card">
        {loading ? (
          <div className="skeleton" style={{ height: 160, borderRadius: "var(--radius-sm)" }} />
        ) : scans.length === 0 ? (
          <div className="empty-state">
            <Inbox size={32} strokeWidth={1.5} />
            <div className="empty-state-title">No scans yet</div>
            <p className="text-muted text-small">
              Run your first scan from the "New Scan" page.
            </p>
          </div>
        ) : (
          <div className="table-wrap">
            <table className="table">
              <thead>
                <tr>
                  <th>Product</th>
                  <th>Scanned at</th>
                  <th>Status</th>
                  <th>Score</th>
                  <th></th>
                </tr>
              </thead>
              <tbody>
                {scans.map((s) => (
                  <tr key={s.id}>
                    <td>{s.product_name || s.image_filename}</td>
                    <td className="text-small text-muted">
                      {new Date(s.created_at).toLocaleString()}
                    </td>
                    <td>
                      <StatusBadge status={s.status} />
                    </td>
                    <td style={{ fontVariantNumeric: "tabular-nums", fontWeight: 700 }}>
                      {s.compliance_score}
                    </td>
                    <td>
                      <div style={{ display: "flex", justifyContent: "flex-end", gap: 6 }}>
                        {confirmingId === s.id ? (
                          <>
                            <span className="text-small text-muted" style={{ alignSelf: "center" }}>
                              Delete?
                            </span>
                            <button
                              className="btn btn-danger btn-sm"
                              onClick={() => handleDelete(s.id)}
                              disabled={deletingId === s.id}
                            >
                              {deletingId === s.id ? <span className="spinner" /> : "Confirm"}
                            </button>
                            <button
                              className="btn btn-ghost btn-sm btn-icon"
                              onClick={() => setConfirmingId(null)}
                              aria-label="Cancel delete"
                              title="Cancel"
                            >
                              <X size={14} />
                            </button>
                          </>
                        ) : (
                          <>
                            <Link to={`/scans/${s.id}`} className="btn btn-ghost btn-sm">
                              View <ArrowRight size={13} />
                            </Link>
                            {canDelete && (
                              <button
                                className="btn btn-ghost btn-sm btn-icon"
                                onClick={() => setConfirmingId(s.id)}
                                aria-label={`Delete ${s.product_name || s.image_filename}`}
                                title="Delete scan"
                              >
                                <Trash2 size={14} />
                              </button>
                            )}
                          </>
                        )}
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </Layout>
  );
}
