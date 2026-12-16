import { ReactNode, useEffect, useRef, useState } from "react";
import { Link, NavLink, Outlet, useLocation, useNavigate } from "react-router-dom";
import { useAuth } from "../contexts/AuthContext";
import { api, Role, SystemStats } from "../api/client";
import {
  Activity,
  CalendarCheck2,
  ChevronDown,
  LogOut,
  Menu,
  ShieldCheck,
  Sliders,
  Users,
  Camera,
  FileClock,
  X,
} from "lucide-react";

interface NavItem {
  to: string;
  label: string;
  index: string;
  icon: typeof Camera;
  minimum: Role;
}

const navItems: NavItem[] = [
  { to: "/live", label: "Monitor", index: "01", icon: Camera, minimum: "admin" },
  { to: "/events", label: "Activity", index: "02", icon: Activity, minimum: "admin" },
  { to: "/people", label: "People", index: "03", icon: Users, minimum: "admin" },
  {
    to: "/attendance",
    label: "Attendance",
    index: "04",
    icon: CalendarCheck2,
    minimum: "viewer",
  },
  { to: "/settings", label: "System", index: "05", icon: Sliders, minimum: "admin" },
  { to: "/accounts", label: "Access", index: "06", icon: ShieldCheck, minimum: "admin" },
  { to: "/audit", label: "Audit", index: "07", icon: FileClock, minimum: "admin" },
];

const ROLE_LABEL: Record<Role, string> = {
  viewer: "Viewer",
  admin: "Admin",
  superadmin: "Superadmin",
};

function initials(label: string | null): string {
  if (!label) return "—";
  const parts = label.trim().split(/\s+/).filter(Boolean);
  if (parts.length === 0) return "—";
  return parts
    .slice(0, 2)
    .map((part) => part.charAt(0).toUpperCase())
    .join("");
}

function Brand() {
  return (
    <Link className="brand" to="/live" aria-label="FRS home">
      <svg className="brand-mark" viewBox="0 0 32 32" aria-hidden="true">
        <path
          d="M4 11V5h6M22 5h6v6M28 21v6h-6M10 27H4v-6"
          fill="none"
          stroke="currentColor"
          strokeWidth="1.8"
          strokeLinecap="round"
        />
        <circle cx="16" cy="16" r="3.2" fill="var(--accent-light)" stroke="none" />
      </svg>
      <span className="brand-text">
        <strong>FRS</strong>
        <small>Attendance &amp; Entry</small>
      </span>
    </Link>
  );
}

export default function Shell({ children }: { children?: ReactNode }) {
  const { logout, hasRole, label, role } = useAuth();
  const navigate = useNavigate();
  const location = useLocation();
  const [stats, setStats] = useState<SystemStats | null>(null);
  const [clock, setClock] = useState(() => new Date());
  const [menuOpen, setMenuOpen] = useState(false);
  const [accountOpen, setAccountOpen] = useState(false);
  const accountRef = useRef<HTMLDivElement>(null);

  const visibleNav = navItems.filter((item) => hasRole(item.minimum));

  useEffect(() => {
    // Viewers cannot read /api/stats, so only load it for admin and above.
    if (!hasRole("admin")) return;
    const load = () => api.getStats().then(setStats).catch(() => {});
    load();
    const interval = setInterval(load, 8000);
    return () => clearInterval(interval);
  }, [hasRole]);

  useEffect(() => {
    const timer = setInterval(() => setClock(new Date()), 1000);
    return () => clearInterval(timer);
  }, []);

  useEffect(() => {
    setMenuOpen(false);
    setAccountOpen(false);
  }, [location.pathname]);

  useEffect(() => {
    document.body.classList.toggle("nav-open", menuOpen);
    return () => document.body.classList.remove("nav-open");
  }, [menuOpen]);

  useEffect(() => {
    if (!menuOpen) return;
    const onKey = (event: KeyboardEvent) => {
      if (event.key === "Escape") setMenuOpen(false);
    };
    document.addEventListener("keydown", onKey);
    return () => document.removeEventListener("keydown", onKey);
  }, [menuOpen]);

  useEffect(() => {
    if (!accountOpen) return;
    const onPointer = (event: MouseEvent) => {
      if (accountRef.current && !accountRef.current.contains(event.target as Node)) {
        setAccountOpen(false);
      }
    };
    const onKey = (event: KeyboardEvent) => {
      if (event.key === "Escape") setAccountOpen(false);
    };
    document.addEventListener("mousedown", onPointer);
    document.addEventListener("keydown", onKey);
    return () => {
      document.removeEventListener("mousedown", onPointer);
      document.removeEventListener("keydown", onKey);
    };
  }, [accountOpen]);

  const handleLogout = () => {
    logout();
    navigate("/login");
  };

  const modeLabel = stats?.mode ? stats.mode.charAt(0).toUpperCase() + stats.mode.slice(1) : "—";
  const relayOpen = stats?.door_state === "unlocked" || stats?.door_state === "open";
  const clockText = clock.toLocaleTimeString("en-GB", { hour12: false });

  return (
    <div className="app">
      <header className="masthead">
        <Brand />

        <nav className="nav" aria-label="Primary">
          {visibleNav.map((item) => (
            <NavLink
              key={item.to}
              to={item.to}
              className={({ isActive }) => `nav-item${isActive ? " is-active" : ""}`}
            >
              <span className="nav-index">{item.index}</span>
              {item.label}
            </NavLink>
          ))}
        </nav>

        <div className="mast-actions">
          {hasRole("admin") && (
            <>
              <span className="mast-live">
                <i className={`dot ${stats?.camera_active ? "dot-live" : "dot-idle"}`} />
                <span className="mono">
                  CAM {stats ? `${stats.cameras_active}/${stats.cameras_total}` : "—"}
                </span>
              </span>
              <span className="mast-mode">{modeLabel}</span>
            </>
          )}
          <span className="mast-clock mono">{clockText}</span>
          <div className="mast-account" ref={accountRef}>
            <button
              className="avatar"
              aria-label="Account menu"
              aria-expanded={accountOpen}
              aria-haspopup="menu"
              onClick={() => setAccountOpen((open) => !open)}
            >
              {initials(label)} <ChevronDown className="icon" />
            </button>
            {accountOpen && (
              <div className="account-menu" role="menu">
                <div className="account-menu-head">
                  <strong>{label ?? "Signed in"}</strong>
                  <span>{role ? `${ROLE_LABEL[role]} · SHARED ACCESS` : "LOCAL SESSION"}</span>
                </div>
                {hasRole("admin") && (
                  <button role="menuitem" onClick={() => navigate("/accounts")}>
                    <ShieldCheck className="icon" /> Access &amp; password
                  </button>
                )}
                <button role="menuitem" onClick={handleLogout}>
                  <LogOut className="icon" /> Sign out
                </button>
              </div>
            )}
          </div>
          <button
            className="mobile-menu"
            aria-label={menuOpen ? "Close menu" : "Open menu"}
            aria-expanded={menuOpen}
            onClick={() => setMenuOpen((open) => !open)}
          >
            {menuOpen ? <X className="icon" /> : <Menu className="icon" />}
          </button>
        </div>
      </header>

      <div className="statusbar">
        <div className="status-item">
          <span className="status-label">Access</span>
          <span className="status-value">
            <i className="dot dot-ok" />
            {role ? ROLE_LABEL[role] : "—"}
          </span>
        </div>
        {hasRole("admin") && (
          <>
            <div className="status-item">
              <span className="status-label">System</span>
              <span className="status-value">
                <i className={`dot ${stats ? "dot-ok" : "dot-idle"}`} />
                {stats ? "Operational" : "Connecting"}
              </span>
            </div>
            <div className="status-item">
              <span className="status-label">Mode</span>
              <span className="status-value">{modeLabel}</span>
            </div>
            <div className="status-item">
              <span className="status-label">Relay</span>
              <span className="status-value">
                <i className={`dot ${relayOpen ? "dot-ok" : "dot-idle"}`} />
                {relayOpen ? "Unlocked" : "Locked"}
              </span>
            </div>
            <div className="status-item">
              <span className="status-label">Cameras</span>
              <span className="status-value">
                {stats ? `${stats.cameras_active} of ${stats.cameras_total} live` : "Standby"}
              </span>
            </div>
            <div className="status-item">
              <span className="status-label">Model</span>
              <span className="status-value mono">buffalo_l</span>
            </div>
            <div className="status-item">
              <span className="status-label">Gallery</span>
              <span className="status-value mono">{stats ? stats.total_people : "—"}</span>
            </div>
            <div className="status-item">
              <span className="status-label">Check-ins</span>
              <span className="status-value mono">{stats ? stats.today_attendance : "—"}</span>
            </div>
          </>
        )}
        <div className="status-spacer" />
        <div className="status-item">
          <span className="status-label">Local time</span>
          <span className="status-value mono">{clockText}</span>
        </div>
      </div>

      {menuOpen && (
        <div className="mobile-nav-scrim" onClick={() => setMenuOpen(false)} aria-hidden="true" />
      )}
      <nav className={`mobile-nav${menuOpen ? " is-open" : ""}`} aria-label="Mobile navigation">
        {visibleNav.map((item) => (
          <NavLink
            key={item.to}
            to={item.to}
            className={({ isActive }) => (isActive ? "is-active" : "")}
          >
            <span>{item.index}</span>
            {item.label}
          </NavLink>
        ))}
        <button className="mobile-signout" onClick={handleLogout}>
          <LogOut className="icon" /> Sign out
        </button>
      </nav>

      <main className="workspace">{children ?? <Outlet />}</main>
    </div>
  );
}
