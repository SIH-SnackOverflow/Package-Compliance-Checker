import { useEffect, useState } from "react";
import { useParams, Link } from "react-router-dom";
import { ArrowLeft, AlertCircle, Loader2, Save, Scale, Clock } from "lucide-react";
import Layout from "../components/Layout";
import CaseStatusBadge from "../components/CaseStatusBadge";
import StatusBadge from "../components/StatusBadge";
import { useAuth } from "../context/AuthContext";
import { getCase, updateCase, fetchUsers } from "../api/client";

const CAN_MANAGE_ROLES = new Set(["admin", "inspector"]);

const STATUS_OPTIONS = [
  ["open", "Open"],
  ["notice_issued", "Notice issued"],
  ["under_review", "Under review"],
  ["resolved", "Resolved"],
  ["appealed", "Appealed"],
  ["dismissed", "Dismissed"],
];

const EVENT_LABEL = {
  created: "Case opened",
  status_changed: "Status changed",
  assigned: "Reassigned",
  note: "Note added",
};

function toDateInputValue(iso) {
  if (!iso) return "";
  return iso.slice(0, 10);
}

export default function CaseDetail() {
  const { caseId } = useParams();
  const { user } = useAuth();
  const canManage = CAN_MANAGE_ROLES.has(user?.role);

  const [item, setItem] = useState(null);
  const [users, setUsers] = useState([]);
  const [error, setError] = useState("");

  const [statusDraft, setStatusDraft] = useState("open");
  const [assigneeDraft, setAssigneeDraft] = useState("");
  const [dueDateDraft, setDueDateDraft] = useState("");
  const [noteDraft, setNoteDraft] = useState("");
  const [saving, setSaving] = useState(false);
  const [saveError, setSaveError] = useState("");

  useEffect(() => {
    getCase(caseId)
      .then((c) => {
        setItem(c);
        setStatusDraft(c.status);
        setAssigneeDraft(c.assigned_to || "");
        setDueDateDraft(toDateInputValue(c.due_date));
      })
      .catch(() => setError("Could not load this case."));
    fetchUsers()
      .then(setUsers)
      .catch(() => {
        /* assignment dropdown just stays empty */
      });
  }, [caseId]);

  async function handleSave() {
    setSaving(true);
    setSaveError("");
    try {
      const updated = await updateCase(caseId, {
        status: statusDraft,
        assigned_to: assigneeDraft || null,
        due_date: dueDateDraft ? new Date(dueDateDraft).toISOString() : null,
        note: noteDraft.trim() || undefined,
      });
      setItem(updated);
      setNoteDraft("");
    } catch {
      setSaveError("Could not save these changes. Try again.");
    } finally {
      setSaving(false);
    }
  }

  if (error) {
    return (
      <Layout>
        <div className="alert alert-error">
          <AlertCircle size={16} />
          <span>{error}</span>
        </div>
        <Link to="/cases" className="btn btn-ghost">
          <ArrowLeft size={14} /> Back to cases
        </Link>
      </Layout>
    );
  }

  if (!item) {
    return (
      <Layout>
        <div className="page-loading">
          <Loader2 size={18} className="spin-icon" />
          Loading case…
        </div>
      </Layout>
    );
  }

  const dirty =
    statusDraft !== item.status ||
    (assigneeDraft || "") !== (item.assigned_to || "") ||
    dueDateDraft !== toDateInputValue(item.due_date) ||
    noteDraft.trim().length > 0;

  return (
    <Layout>
      <Link to="/cases" className="btn btn-ghost btn-sm" style={{ marginBottom: 14 }}>
        <ArrowLeft size={13} /> Back to cases
      </Link>

      <div className="page-header">
        <div>
          <h1>{item.title || item.scan_product_name}</h1>
          <p className="text-muted">
            Opened {new Date(item.created_at).toLocaleString()} by {item.created_by_username || "—"}
          </p>
        </div>
        <div style={{ display: "flex", alignItems: "center", gap: 10 }}>
          <CaseStatusBadge status={item.status} />
        </div>
      </div>

      <div className="result-grid">
        <div className="card">
          <h2>Linked scan</h2>
          <div style={{ display: "flex", alignItems: "center", gap: 12, marginBottom: 10 }}>
            {item.scan_status && <StatusBadge status={item.scan_status} />}
            {item.scan_compliance_score != null && (
              <span style={{ fontWeight: 800, fontVariantNumeric: "tabular-nums" }}>
                {item.scan_compliance_score}
                <span className="text-muted" style={{ fontSize: 12, fontWeight: 600 }}>
                  {" "}
                  / 100
                </span>
              </span>
            )}
          </div>
          <p className="text-muted text-small" style={{ marginBottom: 12 }}>
            {item.scan_product_name}
          </p>
          <Link to={`/scans/${item.scan_id}`} className="btn btn-ghost btn-sm">
            <Scale size={13} /> View full compliance report
          </Link>
        </div>

        <div className="card">
          <h2>Case timeline</h2>
          {item.events.length === 0 ? (
            <p className="text-muted text-small">No activity yet.</p>
          ) : (
            <div style={{ display: "flex", flexDirection: "column", gap: 10 }}>
              {item.events.map((e) => (
                <div key={e.id} style={{ display: "flex", gap: 10, alignItems: "flex-start" }}>
                  <Clock size={14} className="text-muted" style={{ marginTop: 3, flexShrink: 0 }} />
                  <div>
                    <div className="text-small" style={{ fontWeight: 700 }}>
                      {EVENT_LABEL[e.event_type] || e.event_type}
                      {e.event_type === "status_changed" && e.from_status && e.to_status && (
                        <span className="text-muted" style={{ fontWeight: 500 }}>
                          {" "}
                          — {e.from_status} → {e.to_status}
                        </span>
                      )}
                    </div>
                    {e.note && <div className="text-small text-muted">{e.note}</div>}
                    <div className="text-small text-muted">
                      {e.actor_username || "system"} · {new Date(e.created_at).toLocaleString()}
                    </div>
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>
      </div>

      {canManage && (
        <div className="card">
          <h2>Update case</h2>
          <div className="correction-form" style={{ maxWidth: 480 }}>
            <div className="field">
              Status
              <select className="select" value={statusDraft} onChange={(e) => setStatusDraft(e.target.value)}>
                {STATUS_OPTIONS.map(([value, label]) => (
                  <option key={value} value={value}>
                    {label}
                  </option>
                ))}
              </select>
            </div>
            <div className="field">
              Assigned to
              <select className="select" value={assigneeDraft} onChange={(e) => setAssigneeDraft(e.target.value)}>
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
                value={dueDateDraft}
                onChange={(e) => setDueDateDraft(e.target.value)}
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
              Add a note (optional)
              <textarea
                rows={2}
                value={noteDraft}
                onChange={(e) => setNoteDraft(e.target.value)}
                placeholder="Logged to the case timeline with your name and a timestamp."
              />
            </div>
            {saveError && (
              <div className="alert alert-error">
                <AlertCircle size={14} />
                <span className="text-small">{saveError}</span>
              </div>
            )}
            <div className="correction-form-row">
              <button className="btn btn-primary btn-sm" onClick={handleSave} disabled={saving || !dirty}>
                {saving ? <span className="spinner" /> : <Save size={13} />}
                Save changes
              </button>
            </div>
          </div>
        </div>
      )}
    </Layout>
  );
}
