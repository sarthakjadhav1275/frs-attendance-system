import { FormEvent, useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { useAuth } from "../contexts/AuthContext";
import { api } from "../api/client";
import { AlertCircle, Eye, EyeOff, LogIn, ShieldCheck } from "lucide-react";

function LoginBrand() {
  return (
    <div className="login-brand">
      <div className="brand" aria-label="FRS">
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
      </div>

      <div className="login-copy">
        <div className="login-kicker">FRS / Access &amp; Attendance</div>
        <h1>
          Presence,
          <br />
          <em>verified.</em>
        </h1>
        <p>
          Local face recognition for attendance and controlled entry. No cloud, no
          cards, no ambiguity.
        </p>
        <div className="login-lines">
          <div className="login-line">
            <i className="dot dot-ok" /> MODEL BUFFALO_L <b>LOCAL</b>
          </div>
          <div className="login-line">
            <i className="dot dot-ok" /> DATA STORE <b>SQLITE / LOCAL</b>
          </div>
          <div className="login-line">
            <i className="dot dot-ok" /> API BINDING <b>LOCALHOST</b>
          </div>
        </div>
      </div>

      <div className="login-foot">
        <span>FRS v1.0</span>
        <span>LOCALHOST ONLY</span>
        <span>© 2026</span>
      </div>
      <div className="login-graphic" aria-hidden="true" />
      <div className="login-corners" aria-hidden="true">
        <i />
        <i />
        <i />
        <i />
      </div>
    </div>
  );
}

export default function Login() {
  const [password, setPassword] = useState("");
  const [confirmPassword, setConfirmPassword] = useState("");
  const [showPassword, setShowPassword] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);
  const [setupRequired, setSetupRequired] = useState(false);
  const [checkingStatus, setCheckingStatus] = useState(true);
  const [clock, setClock] = useState(() => new Date());

  const { login, setupPassword, authenticated, hasRole } = useAuth();
  const navigate = useNavigate();

  const destination = () => (hasRole("admin") ? "/live" : "/attendance");

  useEffect(() => {
    const timer = setInterval(() => setClock(new Date()), 1000);
    return () => clearInterval(timer);
  }, []);

  useEffect(() => {
    if (authenticated) {
      navigate(destination(), { replace: true });
      return;
    }

    const checkStatus = async () => {
      try {
        const st = await api.getAuthStatus();
        setSetupRequired(st.setup_required);
      } catch {
        setSetupRequired(false);
      } finally {
        setCheckingStatus(false);
      }
    };
    checkStatus();
  }, [authenticated, navigate]);

  const handleSubmit = async (event: FormEvent) => {
    event.preventDefault();
    if (!password.trim()) return;

    setError(null);
    setLoading(true);

    try {
      if (setupRequired) {
        if (password.length < 8) {
          setError("Password must be at least 8 characters.");
          setLoading(false);
          return;
        }
        if (password !== confirmPassword) {
          setError("Passwords do not match.");
          setLoading(false);
          return;
        }
        const role = await setupPassword(password);
        navigate(role === "viewer" ? "/attendance" : "/live", { replace: true });
      } else {
        const role = await login(password);
        navigate(role === "viewer" ? "/attendance" : "/live", { replace: true });
      }
    } catch (err: any) {
      const detail = err.response?.data?.detail;
      const status = err.response?.status;

      if (status === 429) {
        setError(detail || "Too many failed attempts. Please wait and try again.");
      } else if (status === 403) {
        setSetupRequired(true);
        setError("Please set your administrator password.");
      } else {
        setError(detail || "Invalid administrator password.");
      }
    } finally {
      setLoading(false);
    }
  };

  const clockText = clock.toLocaleTimeString("en-GB", { hour12: false });

  if (checkingStatus) {
    return (
      <div className="login">
        <LoginBrand />
        <div className="login-form-side">
          <div className="login-form">
            <div className="login-kicker">Administrator</div>
            <h2>Checking session</h2>
            <p>Verifying local authentication state…</p>
            <div className="loading-state">
              <span className="spinner" />
              Initializing…
            </div>
          </div>
        </div>
      </div>
    );
  }

  return (
    <div className="login">
      <LoginBrand />

      <div className="login-form-side">
        <form className="login-form" onSubmit={handleSubmit}>
          <div className="login-kicker">{setupRequired ? "First run" : "Shared access"}</div>
          <h2>{setupRequired ? "Set password" : "Sign in"}</h2>
          <p>
            {setupRequired
              ? "Create the owner (superadmin) password for this installation."
              : "Your password decides your access level: viewer, admin or superadmin."}
          </p>

          <div className="field">
            <label htmlFor="password">
              {setupRequired ? "New password" : "Password"}
            </label>
            <div className="password-wrap">
              <input
                id="password"
                type={showPassword ? "text" : "password"}
                value={password}
                onChange={(event) => setPassword(event.target.value)}
                placeholder={
                  setupRequired ? "At least 8 characters" : "Enter your password"
                }
                autoComplete={setupRequired ? "new-password" : "current-password"}
                autoFocus
              />
              <button
                type="button"
                className="password-toggle"
                aria-label={showPassword ? "Hide password" : "Show password"}
                onClick={() => setShowPassword((visible) => !visible)}
              >
                {showPassword ? (
                  <EyeOff className="icon" />
                ) : (
                  <Eye className="icon" />
                )}
              </button>
            </div>
          </div>

          {setupRequired && (
            <div className="field">
              <label htmlFor="confirm-password">Confirm password</label>
              <div className="password-wrap">
                <input
                  id="confirm-password"
                  type={showPassword ? "text" : "password"}
                  value={confirmPassword}
                  onChange={(event) => setConfirmPassword(event.target.value)}
                  placeholder="Repeat password"
                  autoComplete="new-password"
                />
              </div>
            </div>
          )}

          {error && (
            <div className="notice notice-error">
              <AlertCircle className="icon" />
              <span>{error}</span>
            </div>
          )}

          <button
            className="btn btn-primary"
            type="submit"
            disabled={loading || !password.trim()}
          >
            {loading ? <span className="spinner spinner-sm" /> : <LogIn className="icon" />}
            {loading
              ? setupRequired
                ? "Saving…"
                : "Signing in…"
              : setupRequired
              ? "Save & enter"
              : "Sign in"}
          </button>

          <div className="login-note">
            <ShieldCheck className="icon" />
            <span>
              {setupRequired
                ? "At least 8 characters, not “admin”. Stored as a salted scrypt hash."
                : "Accounts are shared per access level. Face data and embeddings never leave this machine."}
            </span>
          </div>

          <div className="login-meta">
            <span>FRS v1.0</span>
            <span>LOCALHOST ONLY</span>
            <span>
              LOCAL TIME <b>{clockText}</b>
            </span>
          </div>
        </form>
      </div>
    </div>
  );
}
