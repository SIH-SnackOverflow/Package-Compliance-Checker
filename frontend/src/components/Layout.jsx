import { useEffect, useState } from "react";
import { NavLink, useNavigate } from "react-router-dom";
import { ShieldCheck, LayoutDashboard, ScanLine, Layers, History, Gavel, LogOut, Sun, Moon } from "lucide-react";
import { useAuth } from "../context/AuthContext";

function useTheme() {
  const [theme, setTheme] = useState(() => {
    try {
      return localStorage.getItem("theme") || "system";
    } catch {
      return "system";
    }
  });

  useEffect(() => {
    if (theme === "system") {
      document.documentElement.removeAttribute("data-theme");
    } else {
      document.documentElement.setAttribute("data-theme", theme);
    }
    try {
      if (theme === "system") localStorage.removeItem("theme");
      else localStorage.setItem("theme", theme);
    } catch {
      /* localStorage unavailable (private mode etc.) — theme just won't persist */
    }
  }, [theme]);

  function toggle() {
    setTheme((t) => {
      const isDark = t === "dark" || (t === "system" && window.matchMedia("(prefers-color-scheme: dark)").matches);
      return isDark ? "light" : "dark";
    });
  }

  return { theme, toggle };
}

export default function Layout({ children }) {
  const { user, logout } = useAuth();
  const navigate = useNavigate();
  const { theme, toggle: toggleTheme } = useTheme();
  const isDark = theme === "dark" || (theme === "system" && window.matchMedia?.("(prefers-color-scheme: dark)").matches);

  function handleLogout() {
    logout();
    navigate("/login");
  }

  const initials = (user?.full_name || user?.username || "?")
    .split(/\s+/)
    .filter(Boolean)
    .slice(0, 2)
    .map((p) => p[0].toUpperCase())
    .join("");

  return (
    <div className="app-shell">
      <aside className="sidebar">
        <div className="sidebar-brand">
          <span className="sidebar-brand-mark">
            <ShieldCheck size={20} strokeWidth={2.25} />
          </span>
          <div>
            <div className="sidebar-brand-title">Package Compliance</div>
            <div className="sidebar-brand-sub">SIH26034 · DoCA</div>
          </div>
        </div>

        <nav className="sidebar-nav">
          <NavLink to="/dashboard" className={({ isActive }) => (isActive ? "active" : "")} title="Dashboard">
            <LayoutDashboard size={17} />
            <span>Dashboard</span>
          </NavLink>
          <NavLink to="/scan" className={({ isActive }) => (isActive ? "active" : "")} title="New Scan">
            <ScanLine size={17} />
            <span>New Scan</span>
          </NavLink>
          <NavLink to="/scan/batch" className={({ isActive }) => (isActive ? "active" : "")} title="Batch Scan">
            <Layers size={17} />
            <span>Batch Scan</span>
          </NavLink>
          <NavLink to="/history" className={({ isActive }) => (isActive ? "active" : "")} title="Scan History">
            <History size={17} />
            <span>Scan History</span>
          </NavLink>
          <NavLink to="/cases" className={({ isActive }) => (isActive ? "active" : "")} title="Enforcement Cases">
            <Gavel size={17} />
            <span>Cases</span>
          </NavLink>
        </nav>

        <div className="sidebar-footer">
          <div className="sidebar-user">
            <span className="avatar-circle" aria-hidden="true">{initials}</span>
            <div className="sidebar-user-text">
              <div className="sidebar-user-name">{user?.full_name || user?.username}</div>
              <div className="sidebar-user-role">{user?.role}</div>
            </div>
          </div>
          <div style={{ display: "flex", gap: 6, flexShrink: 0 }}>
            <button
              className="theme-toggle"
              onClick={toggleTheme}
              title={isDark ? "Switch to light mode" : "Switch to dark mode"}
              aria-label={isDark ? "Switch to light mode" : "Switch to dark mode"}
            >
              {isDark ? <Sun size={15} /> : <Moon size={15} />}
            </button>
            <button
              className="btn btn-ghost btn-sm"
              onClick={handleLogout}
              title="Log out"
              aria-label="Log out"
            >
              <LogOut size={15} />
            </button>
          </div>
        </div>
      </aside>
      <main className="main-content">{children}</main>
    </div>
  );
}
