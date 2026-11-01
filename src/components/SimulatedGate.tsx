import React, { useEffect, useState } from "react";
import { 
  DoorClosed, 
  DoorOpen, 
  ShieldCheck, 
  ShieldAlert, 
  CheckCircle2, 
  XCircle, 
  Radio, 
  KeyRound, 
  Loader2 
} from "lucide-react";

export interface GateStateProps {
  status: "idle" | "granted" | "denied";
  doorState: "locked" | "unlocked";
  personName?: string | null;
  personId?: string | null;
  reason?: string | null;
  score?: number | null;
  onManualUnlock?: () => Promise<void>;
  unlocking?: boolean;
}

export default function SimulatedGate({
  status,
  doorState,
  personName,
  personId,
  reason,
  score,
  onManualUnlock,
  unlocking = false,
}: GateStateProps) {
  // Countdown progress state for granted/unlocked state
  const [progress, setProgress] = useState<number>(100);
  const [remainingTime, setRemainingTime] = useState<number>(3.0);

  useEffect(() => {
    if (doorState === "unlocked" || status === "granted") {
      setProgress(100);
      setRemainingTime(3.0);
      const totalMs = 3000;
      const intervalMs = 50;
      const step = (intervalMs / totalMs) * 100;

      const timer = setInterval(() => {
        setProgress((prev) => {
          if (prev <= step) {
            clearInterval(timer);
            return 0;
          }
          return prev - step;
        });
        setRemainingTime((prev) => Math.max(0, +(prev - 0.05).toFixed(1)));
      }, intervalMs);

      return () => clearInterval(timer);
    } else {
      setProgress(0);
      setRemainingTime(0);
    }
  }, [status, doorState]);

  const isGranted = status === "granted" || doorState === "unlocked";
  const isDenied = status === "denied" && doorState === "locked";

  return (
    <div
      className={`relative rounded-xl border p-4 transition-all duration-300 shadow-sm ${
        isGranted
          ? "bg-[#00e599]/10 border-[#00e599]/50 shadow-[0_0_20px_rgba(0,229,153,0.15)]"
          : isDenied
          ? "bg-[#ff3b5c]/10 border-[#ff3b5c]/50 shadow-[0_0_20px_rgba(255,59,92,0.15)]"
          : "bg-[#12141c] border-[#1d2230]"
      }`}
    >
      {/* Top Banner Row */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 pb-3 border-b border-[#1d2230]/70">
        <div className="flex items-center gap-2.5">
          {/* Status Indicator Icon */}
          <div
            className={`w-9 h-9 rounded-lg flex items-center justify-center border transition-all duration-300 ${
              isGranted
                ? "bg-[#00e599]/20 text-[#00e599] border-[#00e599]/40 shadow-xs"
                : isDenied
                ? "bg-[#ff3b5c]/20 text-[#ff3b5c] border-[#ff3b5c]/40 shadow-xs"
                : "bg-[#181b24] text-[#9aa3b8] border-[#2a3144]"
            }`}
          >
            {isGranted ? (
              <DoorOpen className="w-5 h-5 text-[#00e599] stroke-[2.2]" />
            ) : isDenied ? (
              <XCircle className="w-5 h-5 text-[#ff3b5c] stroke-[2.2]" />
            ) : (
              <DoorClosed className="w-5 h-5 text-[#9aa3b8]" />
            )}
          </div>

          <div>
            <div className="flex items-center gap-2">
              <span className="text-xs font-mono uppercase tracking-wider text-[#9aa3b8]">
                Simulated Entry Turnstile
              </span>
              <span
                className={`text-[10px] font-mono px-2 py-0.5 rounded font-semibold tracking-wide border uppercase ${
                  isGranted
                    ? "bg-[#00e599]/20 text-[#00e599] border-[#00e599]/40 animate-pulse"
                    : isDenied
                    ? "bg-[#ff3b5c]/20 text-[#ff3b5c] border-[#ff3b5c]/40"
                    : "bg-[#181b24] text-[#9aa3b8] border-[#2a3144]"
                }`}
              >
                {isGranted
                  ? "GATE UNLOCKED — PASS ALLOWED"
                  : isDenied
                  ? "GATE LOCKED — ACCESS DENIED"
                  : "ARMED & SECURE"}
              </span>
            </div>
            <div className="text-sm font-semibold tracking-tight text-[#f3f4f8] mt-0.5">
              {isGranted ? (
                <span className="text-[#00e599] flex items-center gap-1.5">
                  <CheckCircle2 className="w-4 h-4 text-[#00e599]" />
                  Authorized: {personName || personId || "Admin Manual Pass"}
                </span>
              ) : isDenied ? (
                <span className="text-[#ff3b5c] flex items-center gap-1.5">
                  <ShieldAlert className="w-4 h-4 text-[#ff3b5c]" />
                  Denied: {reason || "Access rejected (unrecognized identity or spoof alert)"}
                </span>
              ) : (
                <span className="text-[#9aa3b8]">
                  Standing by. Approach camera to verify credentials.
                </span>
              )}
            </div>
          </div>
        </div>

        {/* Manual Pulse Unlock Action */}
        {onManualUnlock && (
          <button
            onClick={onManualUnlock}
            disabled={unlocking || isGranted}
            className={`inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-mono font-medium border transition-colors cursor-pointer shrink-0 disabled:opacity-50 disabled:cursor-not-allowed ${
              isGranted
                ? "bg-[#00e599]/20 text-[#00e599] border-[#00e599]/40"
                : "bg-[#181b24] hover:bg-[#202532] text-[#f3f4f8] border-[#2a3144]"
            }`}
          >
            {unlocking ? (
              <Loader2 className="w-3.5 h-3.5 animate-spin text-[#00e599]" />
            ) : (
              <KeyRound className="w-3.5 h-3.5 text-[#9aa3b8]" />
            )}
            <span>{isGranted ? "Gate Open (3s)" : "Test Pass Pulse"}</span>
          </button>
        )}
      </div>

      {/* Visual Turnstile Wings & Barrier Display */}
      <div className="mt-3 grid grid-cols-1 md:grid-cols-3 gap-3 items-center">
        {/* Left Wing Barrier */}
        <div
          className={`h-2 rounded-full transition-all duration-300 ${
            isGranted
              ? "bg-[#00e599] shadow-[0_0_12px_#00e599]"
              : isDenied
              ? "bg-[#ff3b5c] shadow-[0_0_12px_#ff3b5c]"
              : "bg-[#2a3144]"
          }`}
        />

        {/* Center Barrier Portal Graphic */}
        <div className="flex items-center justify-center gap-3 text-xs font-mono">
          <div
            className={`px-3 py-1 rounded-md border text-center transition-all ${
              isGranted
                ? "bg-[#00e599]/20 border-[#00e599]/50 text-[#00e599]"
                : isDenied
                ? "bg-[#ff3b5c]/20 border-[#ff3b5c]/50 text-[#ff3b5c]"
                : "bg-[#181b24] border-[#2a3144] text-[#5c657a]"
            }`}
          >
            {isGranted ? "OPEN [ === 🔓 === ]" : isDenied ? "LOCKED [ = ⛔ = ]" : "IDLE [ — 🔒 — ]"}
          </div>
          {score !== null && score !== undefined && (
            <div className="text-[11px] font-mono text-[#9aa3b8] tabular-nums">
              Score: <span className="text-[#f3f4f8] font-semibold">{score.toFixed(3)}</span>
            </div>
          )}
        </div>

        {/* Right Wing Barrier */}
        <div
          className={`h-2 rounded-full transition-all duration-300 ${
            isGranted
              ? "bg-[#00e599] shadow-[0_0_12px_#00e599]"
              : isDenied
              ? "bg-[#ff3b5c] shadow-[0_0_12px_#ff3b5c]"
              : "bg-[#2a3144]"
          }`}
        />
      </div>

      {/* Countdown Progress Bar (Only visible during unlocked / granted state) */}
      {isGranted && (
        <div className="mt-3 pt-2 border-t border-[#00e599]/20">
          <div className="flex items-center justify-between text-[11px] font-mono text-[#00e599] mb-1">
            <span className="flex items-center gap-1.5">
              <span className="w-1.5 h-1.5 rounded-full bg-[#00e599] animate-ping" />
              Turnstile Barrier Extended: Pass Permitted
            </span>
            <span className="tabular-nums font-semibold">Auto-locking in {remainingTime}s</span>
          </div>
          <div className="w-full bg-[#00e599]/20 rounded-full h-1.5 overflow-hidden">
            <div
              className="bg-[#00e599] h-full transition-all ease-linear"
              style={{ width: `${progress}%` }}
            />
          </div>
        </div>
      )}

      {/* Safety Standard Footnote */}
      <div className="mt-2 text-[10px] font-mono text-[#5c657a] flex items-center justify-between">
        <span>EN 13637 Standard: Physical egress always unimpeded</span>
        <span>Relay: GPIO Pin 18 (Simulated)</span>
      </div>
    </div>
  );
}

