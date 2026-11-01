import React, { useState, useEffect } from "react";
import { api } from "../api/client";
import { 
  Sliders, 
  DoorClosed, 
  CheckCircle2, 
  Camera, 
  Lock, 
  Database,
  Cpu,
  Trash2,
  RefreshCw,
  History,
  Activity,
  X
} from "lucide-react";

export default function Settings() {
  const [mode, setMode] = useState("");
  const [config, setConfig] = useState<{
    tau_attendance: number;
    tau_entry: number;
    margin_delta: number;
    door_open_s?: number;
    passive_threshold?: number;
  } | null>(null);
  const [saving, setSaving] = useState(false);
  const [dbStatus, setDbStatus] = useState<string | null>(null);
  const [busyAction, setBusyAction] = useState<string | null>(null);

  useEffect(() => {
    api.getMode().then((res) => setMode(res.mode));
    api.getConfig().then((res) => setConfig(res));
  }, []);

  const handleModeChange = async (newMode: string) => {
    setSaving(true);
    try {
      await api.setMode(newMode);
      setMode(newMode);
    } finally {
      setSaving(false);
    }
  };

  const handleClearEmbeddings = async () => {
    if (!window.confirm("Are you sure you want to clear ALL registered face embeddings? You will need to re-enroll faces.")) {
      return;
    }
    setBusyAction("embeddings");
    try {
      const res = await api.clearAllEmbeddings();
      setDbStatus(res.message || "Face embeddings cleared successfully.");
    } catch {
      setDbStatus("Failed to clear face embeddings.");
    } finally {
      setBusyAction(null);
    }
  };

  const handleClearAttendance = async () => {
    if (!window.confirm("Are you sure you want to clear all attendance records?")) {
      return;
    }
    setBusyAction("attendance");
    try {
      const res = await api.clearAttendance();
      setDbStatus(res.message || "Attendance records cleared successfully.");
    } catch {
      setDbStatus("Failed to clear attendance records.");
    } finally {
      setBusyAction(null);
    }
  };

  const handleClearEvents = async () => {
    if (!window.confirm("Are you sure you want to clear all real-time event logs?")) {
      return;
    }
    setBusyAction("events");
    try {
      const res = await api.clearEvents();
      setDbStatus(res.message || "Event logs cleared successfully.");
    } catch {
      setDbStatus("Failed to clear event logs.");
    } finally {
      setBusyAction(null);
    }
  };

  const handleFactoryReset = async () => {
    if (!window.confirm("⚠️ FACTORY RESET: This will wipe ALL people, face embeddings, attendance records, and logs. This cannot be undone. Are you sure?")) {
      return;
    }
    setBusyAction("reset");
    try {
      const res = await api.resetDatabase();
      setDbStatus(res.message || "Database factory reset complete.");
    } catch {
      setDbStatus("Failed to reset database.");
    } finally {
      setBusyAction(null);
    }
  };

  return (
    <div className="space-y-5 max-w-4xl">
      {/* Header */}
      <div className="pb-2 border-b border-[#1d2230]">
        <div className="flex items-center gap-2.5">
          <h1 className="text-lg font-semibold tracking-tight text-[#f3f4f8]">
            System Settings & Calibration
          </h1>
          <span className="text-[11px] font-mono px-2 py-0.5 rounded bg-[#181b24] border border-[#2a3144] text-[#9aa3b8]">
            config.yaml
          </span>
        </div>
        <p className="text-xs text-[#9aa3b8] mt-0.5">
          Operating profiles, calibrated decision thresholds, database management, and hardware parameters.
        </p>
      </div>

      {dbStatus && (
        <div className="p-3 rounded-lg bg-[#00e599]/10 border border-[#00e599]/30 text-xs font-mono text-[#00e599] flex items-center justify-between">
          <span>✓ {dbStatus}</span>
          <button 
            onClick={() => setDbStatus(null)} 
            className="text-[#00e599]/70 hover:text-[#00e599] ml-4 cursor-pointer"
          >
            <X className="w-4 h-4" />
          </button>
        </div>
      )}

      {/* Operating Mode Selector */}
      <div className="bg-[#12141c] border border-[#1d2230] rounded-xl p-5 shadow-xs space-y-4">
        <div>
          <h2 className="text-xs font-mono font-medium uppercase tracking-wider text-[#9aa3b8]">Operating Mode</h2>
          <p className="text-xs text-[#5c657a] mt-0.5">
            Select the active decision profile of the face recognition engine.
          </p>
        </div>

        <div className="grid grid-cols-1 sm:grid-cols-2 gap-3.5">
          <div
            onClick={() => handleModeChange("attendance")}
            className={`p-4 rounded-xl border transition-all cursor-pointer flex flex-col justify-between ${
              mode === "attendance"
                ? "border-[#00e599]/40 bg-[#181b24]"
                : "border-[#1d2230] hover:border-[#2a3144] bg-[#090a0f]"
            }`}
          >
            <div>
              <div className="flex items-center justify-between">
                <span className="text-xs font-semibold text-[#f3f4f8]">Attendance Mode</span>
                {mode === "attendance" && (
                  <CheckCircle2 className="w-4 h-4 text-[#00e599]" />
                )}
              </div>
              <p className="text-xs text-[#9aa3b8] mt-1 leading-relaxed">
                Optimized for fast check-ins. Logs First-In and Last-Seen timestamps automatically with cosine cutoff $\tau=0.350$.
              </p>
            </div>
            <div className="mt-4 pt-2.5 border-t border-[#1d2230] flex items-center justify-between text-[11px] font-mono text-[#9aa3b8]">
              <span>Threshold τ:</span>
              <span className="font-semibold text-[#f3f4f8] tabular-nums">
                {config?.tau_attendance.toFixed(3) || "0.350"}
              </span>
            </div>
          </div>

          <div
            onClick={() => handleModeChange("entry")}
            className={`p-4 rounded-xl border transition-all cursor-pointer flex flex-col justify-between ${
              mode === "entry"
                ? "border-[#00e599]/40 bg-[#181b24]"
                : "border-[#1d2230] hover:border-[#2a3144] bg-[#090a0f]"
            }`}
          >
            <div>
              <div className="flex items-center justify-between">
                <span className="text-xs font-semibold text-[#f3f4f8]">Entry Access Mode</span>
                {mode === "entry" && (
                  <CheckCircle2 className="w-4 h-4 text-[#00e599]" />
                )}
              </div>
              <p className="text-xs text-[#9aa3b8] mt-1 leading-relaxed">
                Higher security threshold. Triggers automated simulated door unlock for verified identities with anti-spoofing check ($\tau=0.500$).
              </p>
            </div>
            <div className="mt-4 pt-2.5 border-t border-[#1d2230] flex items-center justify-between text-[11px] font-mono text-[#9aa3b8]">
              <span>Threshold τ:</span>
              <span className="font-semibold text-[#f3f4f8] tabular-nums">
                {config?.tau_entry.toFixed(3) || "0.500"}
              </span>
            </div>
          </div>
        </div>
      </div>

      {/* Database Management & Data Controls */}
      <div className="bg-[#12141c] border border-[#1d2230] rounded-xl p-5 shadow-xs space-y-4">
        <div>
          <h2 className="text-xs font-mono font-medium uppercase tracking-wider text-[#9aa3b8] flex items-center gap-1.5">
            <Database className="w-3.5 h-3.5" />
            <span>Database & Storage Management</span>
          </h2>
          <p className="text-xs text-[#5c657a] mt-0.5">
            Manage local SQLite storage tables, reset embeddings for re-enrollment, or purge historical activity.
          </p>
        </div>

        <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 pt-1">
          {/* Action 1: Clear Embeddings */}
          <div className="p-3.5 rounded-lg border border-[#1d2230] bg-[#090a0f] flex flex-col justify-between">
            <div>
              <div className="flex items-center justify-between">
                <span className="text-xs font-medium text-[#f3f4f8]">Clear Face Embeddings</span>
                <span className="text-[10px] font-mono bg-[#181b24] text-[#9aa3b8] px-1.5 py-0.5 rounded border border-[#2a3144]">embedding table</span>
              </div>
              <p className="text-[11px] text-[#9aa3b8] mt-1 leading-relaxed">
                Deletes all registered ArcFace feature vectors across all members so you can re-enroll fresh face samples. Member profiles remain preserved.
              </p>
            </div>
            <button
              onClick={handleClearEmbeddings}
              disabled={busyAction !== null}
              className="mt-3.5 w-full py-1.5 px-3 text-xs font-mono font-medium rounded-lg bg-[#181b24] border border-[#2a3144] text-[#f3f4f8] hover:bg-[#202532] transition-colors flex items-center justify-center gap-1.5 cursor-pointer disabled:opacity-50"
            >
              <RefreshCw className={`w-3.5 h-3.5 ${busyAction === "embeddings" ? "animate-spin" : ""}`} />
              <span>Clear All Embeddings</span>
            </button>
          </div>

          {/* Action 2: Clear Attendance */}
          <div className="p-3.5 rounded-lg border border-[#1d2230] bg-[#090a0f] flex flex-col justify-between">
            <div>
              <div className="flex items-center justify-between">
                <span className="text-xs font-medium text-[#f3f4f8]">Clear Attendance Logs</span>
                <span className="text-[10px] font-mono bg-[#181b24] text-[#9aa3b8] px-1.5 py-0.5 rounded border border-[#2a3144]">attendance table</span>
              </div>
              <p className="text-[11px] text-[#9aa3b8] mt-1 leading-relaxed">
                Deletes all historical check-in records, First-In and Last-Seen timestamps. Member profiles and face data remain intact.
              </p>
            </div>
            <button
              onClick={handleClearAttendance}
              disabled={busyAction !== null}
              className="mt-3.5 w-full py-1.5 px-3 text-xs font-mono font-medium rounded-lg bg-[#181b24] border border-[#2a3144] text-[#f3f4f8] hover:bg-[#202532] transition-colors flex items-center justify-center gap-1.5 cursor-pointer disabled:opacity-50"
            >
              <History className={`w-3.5 h-3.5 ${busyAction === "attendance" ? "animate-spin" : ""}`} />
              <span>Clear Attendance History</span>
            </button>
          </div>

          {/* Action 3: Clear Event Logs */}
          <div className="p-3.5 rounded-lg border border-[#1d2230] bg-[#090a0f] flex flex-col justify-between">
            <div>
              <div className="flex items-center justify-between">
                <span className="text-xs font-medium text-[#f3f4f8]">Clear Event History</span>
                <span className="text-[10px] font-mono bg-[#181b24] text-[#9aa3b8] px-1.5 py-0.5 rounded border border-[#2a3144]">event table</span>
              </div>
              <p className="text-[11px] text-[#9aa3b8] mt-1 leading-relaxed">
                Wipes real-time pipeline event history (decision scores, liveness metrics, and tracking transitions).
              </p>
            </div>
            <button
              onClick={handleClearEvents}
              disabled={busyAction !== null}
              className="mt-3.5 w-full py-1.5 px-3 text-xs font-mono font-medium rounded-lg bg-[#181b24] border border-[#2a3144] text-[#f3f4f8] hover:bg-[#202532] transition-colors flex items-center justify-center gap-1.5 cursor-pointer disabled:opacity-50"
            >
              <Activity className={`w-3.5 h-3.5 ${busyAction === "events" ? "animate-spin" : ""}`} />
              <span>Clear Event Logs</span>
            </button>
          </div>

          {/* Action 4: Factory Reset */}
          <div className="p-3.5 rounded-lg border border-[#ff3b5c]/20 bg-[#ff3b5c]/5 flex flex-col justify-between">
            <div>
              <div className="flex items-center justify-between">
                <span className="text-xs font-medium text-[#ff3b5c]">Factory Reset Database</span>
                <span className="text-[10px] font-mono bg-[#ff3b5c]/10 text-[#ff3b5c] px-1.5 py-0.5 rounded border border-[#ff3b5c]/20">Full Wipe</span>
              </div>
              <p className="text-[11px] text-[#ff3b5c]/80 mt-1 leading-relaxed">
                Completely deletes all members, all embeddings, attendance logs, and event records. Resets the database to a blank slate.
              </p>
            </div>
            <button
              onClick={handleFactoryReset}
              disabled={busyAction !== null}
              className="mt-3.5 w-full py-1.5 px-3 text-xs font-mono font-medium rounded-lg bg-[#ff3b5c]/20 hover:bg-[#ff3b5c]/30 text-[#ff3b5c] border border-[#ff3b5c]/30 transition-colors flex items-center justify-center gap-1.5 cursor-pointer disabled:opacity-50"
            >
              <Trash2 className={`w-3.5 h-3.5 ${busyAction === "reset" ? "animate-spin" : ""}`} />
              <span>Wipe & Reset Database</span>
            </button>
          </div>
        </div>
      </div>

      {/* Calibrated Thresholds (Read-Only) */}
      <div className="bg-[#12141c] border border-[#1d2230] rounded-xl p-5 shadow-xs space-y-4">
        <div>
          <h2 className="text-xs font-mono font-medium uppercase tracking-wider text-[#9aa3b8]">Calibrated Thresholds (Read-Only)</h2>
          <p className="text-xs text-[#5c657a] mt-0.5">
            Calibrated values determined from benchmark ROC experiments (E2–E5).
          </p>
        </div>

        <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
          <div className="p-3 bg-[#090a0f] border border-[#1d2230] rounded-lg">
            <span className="text-[11px] font-mono uppercase tracking-wider text-[#5c657a] block">
              Attendance Cosine τ
            </span>
            <div className="text-lg font-semibold font-mono text-[#f3f4f8] mt-1 tabular-nums">
              {config?.tau_attendance.toFixed(3) || "0.350"}
            </div>
            <span className="text-[10px] text-[#5c657a] mt-0.5 block">Experiment E2 balanced cutoff</span>
          </div>

          <div className="p-3 bg-[#090a0f] border border-[#1d2230] rounded-lg">
            <span className="text-[11px] font-mono uppercase tracking-wider text-[#5c657a] block">
              Entry Access Cosine τ
            </span>
            <div className="text-lg font-semibold font-mono text-[#f3f4f8] mt-1 tabular-nums">
              {config?.tau_entry.toFixed(3) || "0.500"}
            </div>
            <span className="text-[10px] text-[#5c657a] mt-0.5 block">Strict cutoff (FAR ≤ 0.01%)</span>
          </div>

          <div className="p-3 bg-[#090a0f] border border-[#1d2230] rounded-lg">
            <span className="text-[11px] font-mono uppercase tracking-wider text-[#5c657a] block">
              Margin Delta (Gap)
            </span>
            <div className="text-lg font-semibold font-mono text-[#f3f4f8] mt-1 tabular-nums">
              {config?.margin_delta.toFixed(3) || "0.050"}
            </div>
            <span className="text-[10px] text-[#5c657a] mt-0.5 block">Best vs 2nd best cosine gap</span>
          </div>
        </div>
      </div>

      {/* Hardware & System Info */}
      <div className="bg-[#12141c] border border-[#1d2230] rounded-xl p-5 shadow-xs space-y-4">
        <div>
          <h2 className="text-xs font-mono font-medium uppercase tracking-wider text-[#9aa3b8]">Hardware & Runtime Info</h2>
          <p className="text-xs text-[#5c657a] mt-0.5">
            Integrated camera sensor and local inference stack.
          </p>
        </div>

        <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 text-xs">
          <div className="flex items-center gap-3 p-3 bg-[#090a0f] border border-[#1d2230] rounded-lg">
            <Camera className="w-4 h-4 text-[#9aa3b8] shrink-0" />
            <div>
              <div className="font-medium text-[#f3f4f8]">Camera Device</div>
              <div className="text-[11px] font-mono text-[#5c657a]">HP TrueVision HD Camera (index 0)</div>
            </div>
          </div>

          <div className="flex items-center gap-3 p-3 bg-[#090a0f] border border-[#1d2230] rounded-lg">
            <Cpu className="w-4 h-4 text-[#9aa3b8] shrink-0" />
            <div>
              <div className="font-medium text-[#f3f4f8]">Model Pipeline</div>
              <div className="text-[11px] font-mono text-[#5c657a]">InsightFace buffalo_l (SCRFD + ArcFace)</div>
            </div>
          </div>

          <div className="flex items-center gap-3 p-3 bg-[#090a0f] border border-[#1d2230] rounded-lg">
            <Database className="w-4 h-4 text-[#9aa3b8] shrink-0" />
            <div>
              <div className="font-medium text-[#f3f4f8]">Database Storage</div>
              <div className="text-[11px] font-mono text-[#5c657a]">SQLite (data/frs.db) • Zero Cloud Upload</div>
            </div>
          </div>

          <div className="flex items-center gap-3 p-3 bg-[#090a0f] border border-[#1d2230] rounded-lg">
            <Lock className="w-4 h-4 text-[#9aa3b8] shrink-0" />
            <div>
              <div className="font-medium text-[#f3f4f8]">Emergency Egress Safety</div>
              <div className="text-[11px] text-[#5c657a]">Physical exit never depends on software state</div>
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}
