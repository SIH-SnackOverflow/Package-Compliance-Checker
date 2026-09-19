import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import {
  ResponsiveContainer,
  PieChart,
  Pie,
  Cell,
  Legend,
  Tooltip,
  BarChart,
  Bar,
  XAxis,
  YAxis,
  CartesianGrid,
  LineChart,
  Line,
} from "recharts";
import {
  ClipboardList,
  CheckCircle2,
  XCircle,
  AlertTriangle,
  Gauge,
  Inbox,
  ScanLine,
  ArrowUp,
  ArrowDown,
  Minus,
} from "lucide-react";
import Layout from "../components/Layout";
import { fetchDashboardStats } from "../api/client";

const STATUS_COLORS = {
  Compliant: "#0ca30c",
  "Non-Compliant": "#d03b3b",
  "Needs Review": "#fab219",
};

function StatusTrendChip({ delta, invert = false, suffix = "" }) {
  if (!delta) {
    return (
      <span className="trend-chip trend-chip-flat">
        <Minus size={11} /> No change
      </span>
    );
  }
  const isUp = delta > 0;
  const good = invert ? !isUp : isUp;
  const Icon = isUp ? ArrowUp : ArrowDown;
  return (
    <span className={`trend-chip ${good ? "trend-chip-up" : "trend-chip-down"}`}>
      <Icon size={11} />
      {isUp ? "+" : ""}
      {delta}
      {suffix} vs prev.
    </span>
  );
}

function NeutralTrendChip({ delta }) {
  if (!delta) {
    return (
      <span className="trend-chip trend-chip-flat">
        <Minus size={11} /> No change
      </span>
    );
  }
  const isUp = delta > 0;
  const Icon = isUp ? ArrowUp : ArrowDown;
  return (
    <span className="trend-chip trend-chip-flat">
      <Icon size={11} />
      {isUp ? "+" : ""}
      {delta} vs prev.
    </span>
  );
}

function StatCardSkeleton() {
  return (
    <div className="stat-card">
      <div className="skeleton" style={{ width: 34, height: 34, borderRadius: 10, marginBottom: 12 }} />
      <div className="skeleton" style={{ width: 50, height: 26, borderRadius: 6, marginBottom: 6 }} />
      <div className="skeleton" style={{ width: 80, height: 12, borderRadius: 6 }} />
    </div>
  );
}

function ChartCardSkeleton({ wide }) {
  return (
    <div className={`card ${wide ? "card-wide" : ""}`}>
      <div className="skeleton" style={{ width: 160, height: 14, borderRadius: 6, marginBottom: 16 }} />
      <div className="skeleton" style={{ width: "100%", height: 220, borderRadius: 10 }} />
    </div>
  );
}

export default function Dashboard() {
  const [stats, setStats] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [days, setDays] = useState(30);

  useEffect(() => {
    setLoading(true);
    fetchDashboardStats(days)
      .then((data) => {
        setStats(data);
        setError("");
      })
      .catch(() => setError("Could not load dashboard statistics."))
      .finally(() => setLoading(false));
  }, [days]);

  const trend = stats?.trend || {};
  const showTrend = trend.has_previous_data;

  const pieData = stats
    ? [
        { name: "Compliant", value: stats.compliant },
        { name: "Non-Compliant", value: stats.non_compliant },
        { name: "Needs Review", value: stats.needs_review },
      ]
    : [];

  return (
    <Layout>
      <div className="page-header">
        <div>
          <h1>Enforcement Dashboard</h1>
          <p className="text-muted">
            Compliance status across all scanned packaged commodities.
          </p>
        </div>
        <select value={days} onChange={(e) => setDays(Number(e.target.value))} className="select">
          <option value={7}>Last 7 days</option>
          <option value={30}>Last 30 days</option>
          <option value={90}>Last 90 days</option>
          <option value={3650}>All time</option>
        </select>
      </div>

      {error && (
        <div className="alert alert-error">
          <AlertTriangle size={16} />
          <span>{error}</span>
        </div>
      )}

      {loading && (
        <>
          <div className="stat-grid">
            {Array.from({ length: 5 }).map((_, i) => (
              <StatCardSkeleton key={i} />
            ))}
          </div>
          <div className="chart-grid">
            <ChartCardSkeleton />
            <ChartCardSkeleton />
            <ChartCardSkeleton wide />
          </div>
        </>
      )}

      {!loading && stats && stats.total_scans === 0 && (
        <div className="dashboard-empty fade-up">
          <span className="dashboard-empty-icon">
            <Inbox size={26} strokeWidth={1.75} />
          </span>
          <h2>No scans in this window</h2>
          <p className="text-muted text-small" style={{ maxWidth: 360 }}>
            Nothing has been scanned yet for this time range. Run your first compliance scan to
            start populating the dashboard.
          </p>
          <Link to="/scan" className="btn btn-primary" style={{ marginTop: 16 }}>
            <ScanLine size={15} /> Run a scan
          </Link>
        </div>
      )}

      {!loading && stats && stats.total_scans > 0 && (
        <>
          <div className="stat-grid">
            <div className="stat-card fade-up">
              <span
                className="stat-icon-chip"
                style={{ background: "var(--brand-blue-light)", color: "var(--brand-blue)" }}
              >
                <ClipboardList size={17} strokeWidth={2.25} />
              </span>
              <div className="stat-value">{stats.total_scans}</div>
              <div className="stat-label">Total scans</div>
              {showTrend && <NeutralTrendChip delta={trend.total_scans} />}
            </div>
            <div className="stat-card fade-up">
              <span
                className="stat-icon-chip"
                style={{ background: "var(--status-good-bg)", color: "var(--status-good-text)" }}
              >
                <CheckCircle2 size={17} strokeWidth={2.25} />
              </span>
              <div className="stat-value" style={{ color: "var(--status-good-text)" }}>
                {stats.compliant}
              </div>
              <div className="stat-label">Compliant</div>
              {showTrend && <StatusTrendChip delta={trend.compliant} />}
            </div>
            <div className="stat-card fade-up">
              <span
                className="stat-icon-chip"
                style={{ background: "var(--status-critical-bg)", color: "var(--status-critical-text)" }}
              >
                <XCircle size={17} strokeWidth={2.25} />
              </span>
              <div className="stat-value" style={{ color: "var(--status-critical-text)" }}>
                {stats.non_compliant}
              </div>
              <div className="stat-label">Non-compliant</div>
              {showTrend && <StatusTrendChip delta={trend.non_compliant} invert />}
            </div>
            <div className="stat-card fade-up">
              <span
                className="stat-icon-chip"
                style={{ background: "var(--status-warning-bg)", color: "var(--status-warning-text)" }}
              >
                <AlertTriangle size={17} strokeWidth={2.25} />
              </span>
              <div className="stat-value" style={{ color: "var(--status-warning-text)" }}>
                {stats.needs_review}
              </div>
              <div className="stat-label">Needs review</div>
              {showTrend && <StatusTrendChip delta={trend.needs_review} invert />}
            </div>
            <div className="stat-card fade-up">
              <span
                className="stat-icon-chip"
                style={{ background: "var(--brand-violet-light)", color: "var(--brand-violet)" }}
              >
                <Gauge size={17} strokeWidth={2.25} />
              </span>
              <div className="stat-value">{stats.avg_compliance_score}</div>
              <div className="stat-label">Avg. compliance score</div>
              {showTrend && <StatusTrendChip delta={trend.avg_compliance_score} suffix=" pts" />}
            </div>
          </div>

          <div className="chart-grid">
            <div className="card">
              <h2>Compliance status breakdown</h2>
              <ResponsiveContainer width="100%" height={260}>
                <PieChart>
                  <Pie
                    data={pieData}
                    dataKey="value"
                    nameKey="name"
                    innerRadius={55}
                    outerRadius={90}
                    paddingAngle={2}
                  >
                    {pieData.map((entry) => (
                      <Cell key={entry.name} fill={STATUS_COLORS[entry.name]} />
                    ))}
                  </Pie>
                  <Legend />
                  <Tooltip />
                </PieChart>
              </ResponsiveContainer>
            </div>

            <div className="card">
              <h2>Most common violations</h2>
              {stats.most_common_violations.length === 0 ? (
                <div className="empty-state">
                  <Inbox size={30} strokeWidth={1.5} />
                  <div className="empty-state-title">No violations recorded</div>
                  <p className="text-muted text-small">Nothing recorded in this window.</p>
                </div>
              ) : (
                <ResponsiveContainer width="100%" height={260}>
                  <BarChart
                    data={stats.most_common_violations}
                    layout="vertical"
                    margin={{ left: 12, right: 12 }}
                  >
                    <CartesianGrid strokeDasharray="3 3" horizontal={false} stroke="#e1e0d9" />
                    <XAxis type="number" allowDecimals={false} />
                    <YAxis
                      type="category"
                      dataKey="label"
                      width={160}
                      tick={{ fontSize: 11 }}
                    />
                    <Tooltip />
                    <Bar dataKey="count" fill="#2a78d6" radius={[0, 4, 4, 0]} />
                  </BarChart>
                </ResponsiveContainer>
              )}
            </div>

            <div className="card card-wide">
              <h2>Scans over time</h2>
              {stats.scans_by_day.length === 0 ? (
                <div className="empty-state">
                  <Inbox size={30} strokeWidth={1.5} />
                  <div className="empty-state-title">No scans yet</div>
                  <p className="text-muted text-small">Nothing recorded in this window.</p>
                </div>
              ) : (
                <ResponsiveContainer width="100%" height={220}>
                  <LineChart data={stats.scans_by_day}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#e1e0d9" />
                    <XAxis dataKey="date" tick={{ fontSize: 11 }} />
                    <YAxis allowDecimals={false} />
                    <Tooltip />
                    <Line type="monotone" dataKey="count" stroke="#2a78d6" strokeWidth={2.5} dot />
                  </LineChart>
                </ResponsiveContainer>
              )}
            </div>
          </div>
        </>
      )}
    </Layout>
  );
}
