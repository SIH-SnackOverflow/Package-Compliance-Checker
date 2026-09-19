import { useState } from "react";
import { useNavigate } from "react-router-dom";
import { ShieldCheck, User, Lock, AlertCircle } from "lucide-react";
import { useAuth } from "../context/AuthContext";

export default function Login() {
  const { login } = useAuth();
  const navigate = useNavigate();
  const [username, setUsername] = useState("admin");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [submitting, setSubmitting] = useState(false);

  async function handleSubmit(e) {
    e.preventDefault();
    setError("");
    setSubmitting(true);
    try {
      await login(username, password);
      navigate("/dashboard");
    } catch (err) {
      setError(err?.response?.data?.detail || "Login failed. Check your credentials.");
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <div className="auth-screen">
      <div className="auth-blob auth-blob-1" />
      <div className="auth-blob auth-blob-2" />
      <div className="auth-blob auth-blob-3" />

      <form className="auth-card fade-up" onSubmit={handleSubmit}>
        <div className="auth-header">
          <span className="sidebar-brand-mark">
            <ShieldCheck size={26} strokeWidth={2.25} />
          </span>
          <h1>Automated Package Compliance System</h1>
          <p className="text-muted">
            SIH26034 · Legal Metrology (Packaged Commodities) Rules, 2011
          </p>
        </div>

        {error && (
          <div className="alert alert-error">
            <AlertCircle size={16} />
            <span>{error}</span>
          </div>
        )}

        <label className="field">
          <span>Username</span>
          <div className="input-wrap">
            <User size={15} />
            <input value={username} onChange={(e) => setUsername(e.target.value)} required />
          </div>
        </label>

        <label className="field">
          <span>Password</span>
          <div className="input-wrap">
            <Lock size={15} />
            <input
              type="password"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              required
            />
          </div>
        </label>

        <button className="btn btn-primary btn-block" disabled={submitting} type="submit">
          {submitting && <span className="spinner" />}
          {submitting ? "Signing in…" : "Sign in"}
        </button>

        <p className="text-muted text-small">
          Default seeded account: <code>admin</code> / <code>admin123</code> (run{" "}
          <code>seed_admin.py</code> on the backend first, then change the password).
        </p>
      </form>
    </div>
  );
}
