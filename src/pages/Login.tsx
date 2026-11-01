import React, { useState, useEffect } from "react";
import { useNavigate } from "react-router-dom";
import { useAuth } from "../contexts/AuthContext";
import { Shield, Lock, ArrowRight, Loader2, KeyRound } from "lucide-react";

export default function Login() {
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);
  const { login, authenticated } = useAuth();
  const navigate = useNavigate();

  useEffect(() => {
    if (authenticated) {
      navigate("/live");
    }
  }, [authenticated, navigate]);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!password.trim()) return;
    setLoading(true);
    setError(null);
    try {
      await login(password);
      navigate("/live");
    } catch {
      setError("Invalid admin password. Default is 'admin'");
    } finally {
      setLoading(false);
    }
  };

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
            Vision Attendance & Simulated Entry Relay
          </p>
        </div>

        {/* Card */}
        <div className="bg-[#12141c] border border-[#1d2230] rounded-xl p-6 shadow-2xl">
          <form onSubmit={handleSubmit} className="space-y-4">
            <div>
              <label className="block text-[11px] font-mono uppercase tracking-wider text-[#9aa3b8] mb-1.5">
                Admin Password
              </label>
              <div className="relative">
                <input
                  type="password"
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  className="w-full pl-8 pr-3 py-2 bg-[#090a0f] border border-[#1d2230] rounded-lg text-xs font-mono text-[#f3f4f8] placeholder:text-[#5c657a] focus:outline-none focus:border-[#2a3144] transition-colors"
                  placeholder="Enter password..."
                  autoFocus
                />
                <Lock className="w-3.5 h-3.5 text-[#5c657a] absolute left-2.5 top-2.5" />
              </div>
            </div>

            {error && (
              <div className="p-2.5 rounded-lg bg-[#ff3b5c]/10 border border-[#ff3b5c]/30 text-xs font-mono text-[#ff3b5c]">
                {error}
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
                  <span>Verifying...</span>
                </>
              ) : (
                <>
                  <span>Sign In</span>
                  <ArrowRight className="w-3.5 h-3.5" />
                </>
              )}
            </button>
          </form>

          <div className="mt-5 pt-4 border-t border-[#1d2230] text-center">
            <span className="inline-flex items-center gap-1.5 text-xs text-[#5c657a] font-mono">
              <KeyRound className="w-3.5 h-3.5 text-[#9aa3b8]" />
              Default password: <code className="font-mono bg-[#090a0f] px-1.5 py-0.5 rounded text-[#9aa3b8] border border-[#1d2230]">admin</code>
            </span>
          </div>
        </div>

        <p className="text-center text-[11px] font-mono text-[#5c657a] mt-6">
          Localhost secure instance • Camera index 0
        </p>
      </div>
    </div>
  );
}
