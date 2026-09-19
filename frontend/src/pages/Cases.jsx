import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { Inbox, AlertTriangle, ArrowRight } from "lucide-react";
import Layout from "../components/Layout";
import CaseStatusBadge from "../components/CaseStatusBadge";
import StatusBadge from "../components/StatusBadge";
import { listCases } from "../api/client";

const STATUS_OPTIONS = [
  ["", "All statuses"],
  ["open", "Open"],
  ["notice_issued", "Notice issued"],
  ["under_review", "Under review"],
  ["resolved", "Resolved"],
  ["appealed", "Appealed"],
  ["dismissed", "Dismissed"],
];

export default function Cases() {
  const [cases, setCases] = useState([]);
  const [statusFilter, setStatusFilter] = useState("");
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    setLoading(true);
    listCases(statusFilter ? { status_filter: statusFilter } : {})
      .then(setCases)
      .catch(() => setError("Could not load enforcement cases."))
      .finally(() => setLoading(false));
  }, [statusFilter]);

  return (
    <Layout>
      <div className="page-header">
        <div>
          <h1>Enforcement cases</h1>
          <p className="text-muted">
            Track a non-compliant scan's violation from detection through to resolution.
          </p>
        </div>
        <select value={statusFilter} onChange={(e) => setStatusFilter(e.target.value)} className="select">
          {STATUS_OPTIONS.map(([value, label]) => (
            <option key={value} value={value}>
              {label}
            </option>
          ))}
        </select>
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
        ) : cases.length === 0 ? (
          <div className="empty-state">
            <Inbox size={32} strokeWidth={1.5} />
            <div className="empty-state-title">No cases yet</div>
            <p className="text-muted text-small">
              Open a case from a scan's result page to start tracking enforcement action on it.
            </p>
          </div>
        ) : (
          <div className="table-wrap">
            <table className="table">
              <thead>
                <tr>
                  <th>Case</th>
                  <th>Scan status</th>
                  <th>Case status</th>
                  <th>Assigned to</th>
                  <th>Due</th>
                  <th>Updated</th>
                  <th></th>
                </tr>
              </thead>
              <tbody>
                {cases.map((c) => (
                  <tr key={c.id}>
                    <td>{c.title || c.scan_product_name}</td>
                    <td>{c.scan_status ? <StatusBadge status={c.scan_status} /> : "—"}</td>
                    <td>
                      <CaseStatusBadge status={c.status} />
                    </td>
                    <td className="text-small">{c.assigned_to_username || "Unassigned"}</td>
                    <td className="text-small text-muted">
                      {c.due_date ? new Date(c.due_date).toLocaleDateString() : "—"}
                    </td>
                    <td className="text-small text-muted">{new Date(c.updated_at).toLocaleString()}</td>
                    <td>
                      <Link to={`/cases/${c.id}`} className="btn btn-ghost btn-sm">
                        View <ArrowRight size={13} />
                      </Link>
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
