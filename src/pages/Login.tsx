import React, { useState, useEffect } from "react";
import { useNavigate } from "react-router-dom";
import { useAuth } from "../contexts/AuthContext";
import { api } from "../api/client";
import { Shield, Lock, ArrowRight, Loader2, KeyRound, Eye, EyeOff, CheckCircle2, AlertCircle } from "lucide-react";

export default function Login() {
  const [password, setPassword] = useState("");
  const [confirmPassword, setConfirmPassword] = useState("");
  const [showPassword, setShowPassword] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);
  const [setupRequired, setSetupRequired] = useState(false);
  const [checkingStatus, setCheckingStatus] = useState(true);

  const { login, setupPassword, authenticated } = useAuth();
  const navigate = useNavigate();

  useEffect(() => {
    if (authenticated) {
      navigate("/live");
      return;
    }

    const checkStatus = async () => {
      try {
        const st = await api.getAuthStatus();
        setSetupRequired(st.setup_required);
      } catch {
        // If error, default to normal login mode
        setSetupRequired(false);
      } finally {
        setCheckingStatus(false);
      }
    };
    checkStatus();
  }, [authenticated, navigate]);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!password.trim()) return;

    setError(null);
    setLoading(true);

    try {
      if (setupRequired) {
        if (password.length < 8) {
          setError("Password must be at least 8 characters long.");
          setLoading(false);
          return;
        }
        if (password.trim().toLowerCase() === "admin") {
          setError("Default password 'admin' is insecure and rejected by policy.");
          setLoading(false);
          return;
        }
        if (password !== confirmPassword) {
          setError("Passwords do not match.");
          setLoading(false);
          return;
        }

        await setupPassword(password);
        navigate("/live");
      } else {
        await login(password);
        navigate("/live");
      }
    } catch (err: any) {
      const detail = err.response?.data?.detail;
      const status = err.response?.status;

      if (status === 429) {
        setError(detail || "Account temporarily locked due to repeated failures. Please wait 60s.");
      } else if (status === 403) {
        setSetupRequired(true);
        setError("Setup required: please create your master administrator password below.");
      } else if (password.trim().toLowerCase() === "admin") {
        setError("The default 'admin' is disabled for security. Use 'admin1234' (default) or your configured password.");
      } else {
        setError(detail || "Invalid admin password. Default is 'admin1234'");
      }
    } finally {
      setLoading(false);
    }
  };

  if (checkingStatus) {
    return (
      <div className="min-h-screen bg-[#090a0f] flex justify-center items-center text-[#5c657a] font-mono text-xs">
        <Loader2 className="w-5 h-5 animate-spin mr-2 text-[#00e599]" />
        Initializing security credentials...
      </div>
    );
  }

  return (
    <div className="min-h-screen bg-[#090a0f] flex flex-col justify-center items-center p-4 font-sans select-none antialiased">
      <div className="w-full max-w-sm">
        {/* Brand Icon & Heading */}
        <div className="text-center mb-6">
          <div className="inline-flex items-center justify-center w-10 h-10 rounded-lg bg-[#12141c] border border-[#2a3144] text-[#00e599] mb-3 shadow-xs">
            <Shield className="w-5 h-5 text-[#00e599] stroke-[2.2]" />
          </div>
          <h1 className="text-lg font-semibold tracking-tight text-[#f3f4f8]">
            FRS Studio
          </h1>
          <p className="text-xs text-[#5c657a] mt-0.5 font-mono">
            {setupRequired ? "First-Run Master Security Setup" : "Vision Attendance & Simulated Entry Relay"}
          </p>
        </div>

        {/* Card */}
        <div className="bg-[#12141c] border border-[#1d2230] rounded-xl p-6 shadow-2xl">
          <form onSubmit={handleSubmit} className="space-y-4">
            <div>
              <div className="flex items-center justify-between mb-1.5">
                <label className="block text-[11px] font-mono uppercase tracking-wider text-[#9aa3b8]">
                  {setupRequired ? "Create Master Password" : "Admin Password"}
                </label>
                <button
                  type="button"
                  onClick={() => setShowPassword(!showPassword)}
                  className="text-[11px] font-mono text-[#5c657a] hover:text-[#9aa3b8] flex items-center gap-1 cursor-pointer"
                >
                  {showPassword ? <EyeOff className="w-3 h-3" /> : <Eye className="w-3 h-3" />}
                  <span>{showPassword ? "Hide" : "Show"}</span>
                </button>
              </div>

              <div className="relative">
                <input
                  type={showPassword ? "text" : "password"}
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  className="w-full pl-8 pr-3 py-2 bg-[#090a0f] border border-[#1d2230] rounded-lg text-xs font-mono text-[#f3f4f8] placeholder:text-[#5c657a] focus:outline-none focus:border-[#2a3144] transition-colors"
                  placeholder={setupRequired ? "At least 8 characters..." : "Enter password..."}
                  autoFocus
                />
                <Lock className="w-3.5 h-3.5 text-[#5c657a] absolute left-2.5 top-2.5" />
              </div>
            </div>

            {setupRequired && (
              <div>
                <label className="block text-[11px] font-mono uppercase tracking-wider text-[#9aa3b8] mb-1.5">
                  Confirm Password
                </label>
                <div className="relative">
                  <input
                    type={showPassword ? "text" : "password"}
                    value={confirmPassword}
                    onChange={(e) => setConfirmPassword(e.target.value)}
                    className="w-full pl-8 pr-3 py-2 bg-[#090a0f] border border-[#1d2230] rounded-lg text-xs font-mono text-[#f3f4f8] placeholder:text-[#5c657a] focus:outline-none focus:border-[#2a3144] transition-colors"
                    placeholder="Repeat password..."
                  />
                  <CheckCircle2 className="w-3.5 h-3.5 text-[#5c657a] absolute left-2.5 top-2.5" />
                </div>
              </div>
            )}

            {error && (
              <div className="p-2.5 rounded-lg bg-[#ff3b5c]/10 border border-[#ff3b5c]/30 text-xs font-mono text-[#ff3b5c] flex items-start gap-2">
                <AlertCircle className="w-4 h-4 shrink-0 mt-0.5" />
                <span>{error}</span>
              </div>
            )}

            <button
              type="submit"
              disabled={loading || !password.trim()}
              className="w-full flex items-center justify-center gap-1.5 py-2 px-3 bg-[#f3f4f8] hover:bg-white disabled:bg-[#181b24] disabled:text-[#5c657a] text-[#090a0f] rounded-lg text-xs font-medium transition-colors shadow-xs cursor-pointer disabled:cursor-not-allowed"
            >
              {loading ? (
                <>
                  <Loader2 className="w-3.5 h-3.5 animate-spin" />
                  <span>{setupRequired ? "Configuring Credentials..." : "Verifying..."}</span>
                </>
              ) : (
                <>
                  <span>{setupRequired ? "Save Password & Enter" : "Sign In"}</span>
                  <ArrowRight className="w-3.5 h-3.5" />
                </>
              )}
            </button>
          </form>

          <div className="mt-5 pt-4 border-t border-[#1d2230] text-center">
            {setupRequired ? (
              <span className="text-[11px] text-[#5c657a] font-mono">
                First-time setup: Salted scrypt key derivation ($n=16384, r=8, p=1$).
              </span>
            ) : (
              <div className="space-y-1.5">
                <div className="inline-flex items-center gap-1.5 text-xs text-[#5c657a] font-mono">
                  <KeyRound className="w-3.5 h-3.5 text-[#9aa3b8]" />
                  Default password: <code className="font-mono bg-[#090a0f] px-1.5 py-0.5 rounded text-[#00e599] border border-[#1d2230]">admin1234</code>
                </div>
                <div className="text-[10px] text-[#5c657a] font-mono">
                  Reset anytime via terminal: <code className="text-[#9aa3b8]">python -m frs.cli set-password --password &lt;new&gt;</code>
                </div>
              </div>
            )}
          </div>
        </div>

        <p className="text-center text-[11px] font-mono text-[#5c657a] mt-6">
          Localhost secure instance • Camera index 0
        </p>
      </div>
    </div>
  );
}
