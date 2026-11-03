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
  X,
  Save,
  RotateCcw,
  AlertCircle,
  Video
} from "lucide-react";

export default function Settings() {
  const [mode, setMode] = useState("");
  const [config, setConfig] = useState<{
    tau_attendance: number;
    tau_entry: number;
    margin_delta: number;
    door_open_s?: number;
    passive_threshold?: number;
    camera_index?: number | string;
  } | null>(null);

  // Threshold form state
  const [tauAttendance, setTauAttendance] = useState<number>(0.55);
  const [tauEntry, setTauEntry] = useState<number>(0.65);
  const [marginDelta, setMarginDelta] = useState<number>(0.10);
  const [passiveThreshold, setPassiveThreshold] = useState<number>(0.50);
  const [thresholdSaving, setThresholdSaving] = useState(false);
  const [thresholdMsg, setThresholdMsg] = useState<{ type: "success" | "error"; text: string } | null>(null);

  // Camera switching state
  const [cameraDevices, setCameraDevices] = useState<Array<{ index: number | string; label: string }>>([]);
  const [selectedCamera, setSelectedCamera] = useState<number | string>(0);
  const [switchingCamera, setSwitchingCamera] = useState(false);
  const [cameraMsg, setCameraMsg] = useState<{ type: "success" | "error"; text: string } | null>(null);

  const [saving, setSaving] = useState(false);
  const [dbStatus, setDbStatus] = useState<string | null>(null);
  const [busyAction, setBusyAction] = useState<string | null>(null);

  useEffect(() => {
    loadSettings();
  }, []);

  const loadSettings = async () => {
    try {
      const modeRes = await api.getMode();
      setMode(modeRes.mode);

      const cfgRes = await api.getConfig();
      setConfig(cfgRes);
      if (cfgRes) {
        setTauAttendance(Number(cfgRes.tau_attendance) || 0.55);
        setTauEntry(Number(cfgRes.tau_entry) || 0.65);
        setMarginDelta(Number(cfgRes.margin_delta) || 0.10);
        setPassiveThreshold(Number(cfgRes.passive_threshold) || 0.50);
        if (cfgRes.camera_index !== undefined) {
          setSelectedCamera(cfgRes.camera_index);
        }
      }

      const camRes = await api.getCameraDevices();
      setCameraDevices(camRes.devices || []);
      if (camRes.current_index !== undefined) {
        setSelectedCamera(camRes.current_index);
      }
    } catch (err) {
      console.error("Failed to load settings:", err);
    }
  };

  const handleModeChange = async (newMode: string) => {
    setSaving(true);
    try {
      await api.setMode(newMode);
      setMode(newMode);
    } finally {
      setSaving(false);
    }
  };

  const handleSaveThresholds = async () => {
    setThresholdSaving(true);
    setThresholdMsg(null);
    try {
      const res = await api.updateThresholds({
        tau_attendance: tauAttendance,
        tau_entry: tauEntry,
        margin_delta: marginDelta,
        passive_threshold: passiveThreshold,
      });
      setConfig((prev) => ({
        ...prev,
        ...res.config,
      }));
      setThresholdMsg({ type: "success", text: "Thresholds successfully calibrated and saved to config.yaml" });
    } catch (err: any) {
      const detail = err.response?.data?.detail || "Failed to update thresholds";
      setThresholdMsg({ type: "error", text: detail });
    } finally {
      setThresholdSaving(false);
    }
  };

  const handleResetDefaults = () => {
    setTauAttendance(0.55);
    setTauEntry(0.65);
    setMarginDelta(0.10);
    setPassiveThreshold(0.50);
    setThresholdMsg({ type: "success", text: "Reset form to calibrated defaults (0.55 / 0.65 / 0.10). Click 'Save' to apply." });
  };

  const handleSwitchCamera = async (targetIndex?: number | string) => {
    const idx = targetIndex !== undefined ? targetIndex : selectedCamera;
    setSwitchingCamera(true);
    setCameraMsg(null);
    try {
      const res = await api.switchCamera(idx);
      setSelectedCamera(res.index);
      setCameraMsg({
        type: res.success ? "success" : "error",
        text: res.message || `Camera switched to index ${res.index}`,
      });
      loadSettings();
    } catch (err: any) {
      const detail = err.response?.data?.detail || "Failed to switch camera";
      setCameraMsg({ type: "error", text: detail });
    } finally {
      setSwitchingCamera(false);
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
    if (!window.confirm("Clear all attendance check-in records? This action cannot be undone.")) {
      return;
    }
    setBusyAction("attendance");
    try {
      const res = await api.clearAttendance();
      setDbStatus(res.message || "Attendance history cleared.");
    } catch {
      setDbStatus("Failed to clear attendance history.");
    } finally {
      setBusyAction(null);
    }
  };

  const handleClearEvents = async () => {
    if (!window.confirm("Clear all security audit and decision logs?")) {
      return;
    }
    setBusyAction("events");
    try {
      const res = await api.clearEvents();
      setDbStatus(res.message || "Decision logs cleared.");
    } catch {
      setDbStatus("Failed to clear decision logs.");
    } finally {
      setBusyAction(null);
    }
  };

  const handleResetDatabase = async () => {
    const firstConfirm = window.confirm("WARNING: Complete factory reset will erase all persons, embeddings, logs, and attendance. Are you completely sure?");
    if (!firstConfirm) return;

    const secondConfirm = window.confirm("Final confirmation: This permanently wipes all FRS data. Click OK to proceed.");
    if (!secondConfirm) return;

    setBusyAction("reset");
    try {
      const res = await api.resetDatabase();
      setDbStatus(res.message || "Factory reset complete.");
    } catch (err: any) {
      const detail = err.response?.data?.detail;
      setDbStatus(detail ? `Reset failed: ${detail}` : "Failed to reset database.");
    } finally {
      setBusyAction(null);
    }
  };

  const getThresholdPill = (val: number) => {
    if (val < 0.45) return <span className="text-[10px] font-mono px-1.5 py-0.5 rounded bg-amber-500/10 text-amber-400 border border-amber-500/30">Permissive</span>;
    if (val <= 0.65) return <span className="text-[10px] font-mono px-1.5 py-0.5 rounded bg-[#00e599]/10 text-[#00e599] border border-[#00e599]/30">Balanced (Recommended)</span>;
    return <span className="text-[10px] font-mono px-1.5 py-0.5 rounded bg-blue-500/10 text-blue-400 border border-blue-500/30">Strict</span>;
  };

  return (
    <div className="space-y-6 max-w-4xl">
      {/* Header */}
      <div>
        <div className="flex items-center gap-2">
          <h1 className="text-lg font-semibold tracking-tight text-[#f3f4f8]">System Configuration</h1>
          <span className="text-[11px] font-mono px-2 py-0.5 rounded bg-[#181b24] border border-[#2a3144] text-[#9aa3b8]">
            config.yaml
          </span>
        </div>
        <p className="text-xs text-[#9aa3b8] mt-0.5">
          Operating profiles, calibrated decision thresholds, camera selection, and database management.
        </p>
      </div>

      {/* Operating Profile Mode Card */}
      <div className="bg-[#12141c] border border-[#1d2230] rounded-xl p-5 shadow-xs space-y-4">
        <div>
          <h2 className="text-xs font-mono font-medium uppercase tracking-wider text-[#9aa3b8]">Operating Profile</h2>
          <p className="text-xs text-[#5c657a] mt-0.5">
            Select runtime policy mode governing decision thresholds and action execution.
          </p>
        </div>

        <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
          {/* Attendance Mode */}
          <div 
            onClick={() => handleModeChange("attendance")}
            className={`border rounded-xl p-4 cursor-pointer transition-all flex flex-col justify-between ${
              mode === "attendance" 
                ? "border-[#00e599] bg-[#00e599]/5 shadow-xs" 
                : "border-[#1d2230] hover:border-[#2a3144] bg-[#090a0f]/50"
            }`}
          >
            <div>
              <div className="flex items-center justify-between mb-2">
                <div className="flex items-center gap-2">
                  <Sliders className={`w-4 h-4 ${mode === "attendance" ? "text-[#00e599]" : "text-[#5c657a]"}`} />
                  <span className="font-semibold text-sm text-[#f3f4f8]">Attendance Mode</span>
                </div>
                {mode === "attendance" && (
                  <span className="inline-flex items-center gap-1 text-[11px] font-mono text-[#00e599] bg-[#00e599]/10 px-2 py-0.5 rounded-full border border-[#00e599]/30">
                    <CheckCircle2 className="w-3 h-3" /> ACTIVE
                  </span>
                )}
              </div>
              <p className="text-xs text-[#9aa3b8] mt-1 leading-relaxed">
                Logs verified identities directly to the daily attendance ledger. Duplicate entries suppressed within cooldown window.
              </p>
            </div>
            <div className="mt-4 pt-2.5 border-t border-[#1d2230] flex items-center justify-between text-[11px] font-mono text-[#9aa3b8]">
              <span>Active Threshold τ:</span>
              <span className="font-semibold text-[#f3f4f8] tabular-nums">
                {tauAttendance.toFixed(3)}
              </span>
            </div>
          </div>

          {/* Entry Access Mode */}
          <div 
            onClick={() => handleModeChange("entry")}
            className={`border rounded-xl p-4 cursor-pointer transition-all flex flex-col justify-between ${
              mode === "entry" 
                ? "border-[#00e599] bg-[#00e599]/5 shadow-xs" 
                : "border-[#1d2230] hover:border-[#2a3144] bg-[#090a0f]/50"
            }`}
          >
            <div>
              <div className="flex items-center justify-between mb-2">
                <div className="flex items-center gap-2">
                  <DoorClosed className={`w-4 h-4 ${mode === "entry" ? "text-[#00e599]" : "text-[#5c657a]"}`} />
                  <span className="font-semibold text-sm text-[#f3f4f8]">Physical Entry Mode</span>
                </div>
                {mode === "entry" && (
                  <span className="inline-flex items-center gap-1 text-[11px] font-mono text-[#00e599] bg-[#00e599]/10 px-2 py-0.5 rounded-full border border-[#00e599]/30">
                    <CheckCircle2 className="w-3 h-3" /> ACTIVE
                  </span>
                )}
              </div>
              <p className="text-xs text-[#9aa3b8] mt-1 leading-relaxed">
                Higher security threshold. Triggers simulated door barrier unlock for verified identities with anti-spoofing verification.
              </p>
            </div>
            <div className="mt-4 pt-2.5 border-t border-[#1d2230] flex items-center justify-between text-[11px] font-mono text-[#9aa3b8]">
              <span>Active Threshold τ:</span>
              <span className="font-semibold text-[#f3f4f8] tabular-nums">
                {tauEntry.toFixed(3)}
              </span>
            </div>
          </div>
        </div>
      </div>

      {/* Threshold Adjuster (Calibrated Decision Boundaries) */}
      <div className="bg-[#12141c] border border-[#1d2230] rounded-xl p-5 shadow-xs space-y-5">
        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
          <div>
            <div className="flex items-center gap-2">
              <Sliders className="w-4 h-4 text-[#00e599]" />
              <h2 className="text-xs font-mono font-medium uppercase tracking-wider text-[#9aa3b8]">Threshold Adjuster & Boundaries</h2>
            </div>
            <p className="text-xs text-[#5c657a] mt-0.5">
              Tune cosine similarity cutoffs, runner-up separation gaps, and anti-spoofing gating.
            </p>
          </div>
          <div className="flex items-center gap-2">
            <button
              type="button"
              onClick={handleResetDefaults}
              className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-mono text-[#9aa3b8] hover:text-[#f3f4f8] bg-[#181b24] hover:bg-[#202532] border border-[#2a3144] transition-colors cursor-pointer"
            >
              <RotateCcw className="w-3.5 h-3.5" />
              <span>Defaults</span>
            </button>
            <button
              type="button"
              onClick={handleSaveThresholds}
              disabled={thresholdSaving}
              className="inline-flex items-center gap-1.5 px-3.5 py-1.5 rounded-lg text-xs font-mono font-medium text-[#090a0f] bg-[#00e599] hover:bg-[#00c985] shadow-xs transition-colors cursor-pointer disabled:opacity-50"
            >
              {thresholdSaving ? <RefreshCw className="w-3.5 h-3.5 animate-spin" /> : <Save className="w-3.5 h-3.5" />}
              <span>{thresholdSaving ? "Saving..." : "Save Thresholds"}</span>
            </button>
          </div>
        </div>

        {thresholdMsg && (
          <div className={`p-3 rounded-lg text-xs font-mono flex items-center gap-2 ${
            thresholdMsg.type === "success" 
              ? "bg-[#00e599]/10 text-[#00e599] border border-[#00e599]/30" 
              : "bg-[#ff3b5c]/10 text-[#ff3b5c] border border-[#ff3b5c]/30"
          }`}>
            {thresholdMsg.type === "success" ? <CheckCircle2 className="w-4 h-4 shrink-0" /> : <AlertCircle className="w-4 h-4 shrink-0" />}
            <span>{thresholdMsg.text}</span>
          </div>
        )}

        <div className="grid grid-cols-1 md:grid-cols-2 gap-5">
          {/* Slider 1: tau_attendance */}
          <div className="p-4 bg-[#090a0f] border border-[#1d2230] rounded-xl space-y-2.5">
            <div className="flex items-center justify-between">
              <div>
                <span className="text-xs font-semibold text-[#f3f4f8]">Attendance Match Threshold (τ)</span>
                <span className="block text-[10px] text-[#5c657a] font-mono">Minimum cosine similarity for attendance</span>
              </div>
              {getThresholdPill(tauAttendance)}
            </div>
            <div className="flex items-center gap-3">
              <input
                type="range"
                min="0.20"
                max="0.85"
                step="0.01"
                value={tauAttendance}
                onChange={(e) => setTauAttendance(parseFloat(e.target.value))}
                className="flex-1 accent-[#00e599] cursor-pointer"
              />
              <span className="w-14 text-right font-mono text-sm font-semibold text-[#f3f4f8] tabular-nums bg-[#12141c] px-2 py-1 rounded border border-[#2a3144]">
                {tauAttendance.toFixed(3)}
              </span>
            </div>
          </div>

          {/* Slider 2: tau_entry */}
          <div className="p-4 bg-[#090a0f] border border-[#1d2230] rounded-xl space-y-2.5">
            <div className="flex items-center justify-between">
              <div>
                <span className="text-xs font-semibold text-[#f3f4f8]">Entry Access Threshold (τ)</span>
                <span className="block text-[10px] text-[#5c657a] font-mono">High-security door unlock floor</span>
              </div>
              {getThresholdPill(tauEntry)}
            </div>
            <div className="flex items-center gap-3">
              <input
                type="range"
                min="0.30"
                max="0.90"
                step="0.01"
                value={tauEntry}
                onChange={(e) => setTauEntry(parseFloat(e.target.value))}
                className="flex-1 accent-[#00e599] cursor-pointer"
              />
              <span className="w-14 text-right font-mono text-sm font-semibold text-[#f3f4f8] tabular-nums bg-[#12141c] px-2 py-1 rounded border border-[#2a3144]">
                {tauEntry.toFixed(3)}
              </span>
            </div>
          </div>

          {/* Slider 3: margin_delta */}
          <div className="p-4 bg-[#090a0f] border border-[#1d2230] rounded-xl space-y-2.5">
            <div className="flex items-center justify-between">
              <div>
                <span className="text-xs font-semibold text-[#f3f4f8]">Separation Gap (Margin δ)</span>
                <span className="block text-[10px] text-[#5c657a] font-mono">Best vs 2nd best runner-up gap required</span>
              </div>
              <span className="text-[10px] font-mono px-1.5 py-0.5 rounded bg-[#181b24] text-[#9aa3b8] border border-[#2a3144]">
                {marginDelta >= 0.10 ? "Strong Separation" : "Soft Separation"}
              </span>
            </div>
            <div className="flex items-center gap-3">
              <input
                type="range"
                min="0.01"
                max="0.25"
                step="0.01"
                value={marginDelta}
                onChange={(e) => setMarginDelta(parseFloat(e.target.value))}
                className="flex-1 accent-[#00e599] cursor-pointer"
              />
              <span className="w-14 text-right font-mono text-sm font-semibold text-[#f3f4f8] tabular-nums bg-[#12141c] px-2 py-1 rounded border border-[#2a3144]">
                {marginDelta.toFixed(3)}
              </span>
            </div>
          </div>

          {/* Slider 4: passive_threshold */}
          <div className="p-4 bg-[#090a0f] border border-[#1d2230] rounded-xl space-y-2.5">
            <div className="flex items-center justify-between">
              <div>
                <span className="text-xs font-semibold text-[#f3f4f8]">Liveness Passive Cutoff</span>
                <span className="block text-[10px] text-[#5c657a] font-mono">Anti-spoofing score floor</span>
              </div>
              <span className="text-[10px] font-mono px-1.5 py-0.5 rounded bg-[#181b24] text-[#9aa3b8] border border-[#2a3144]">
                Cutoff: {(passiveThreshold * 100).toFixed(0)}%
              </span>
            </div>
            <div className="flex items-center gap-3">
              <input
                type="range"
                min="0.10"
                max="0.90"
                step="0.05"
                value={passiveThreshold}
                onChange={(e) => setPassiveThreshold(parseFloat(e.target.value))}
                className="flex-1 accent-[#00e599] cursor-pointer"
              />
              <span className="w-14 text-right font-mono text-sm font-semibold text-[#f3f4f8] tabular-nums bg-[#12141c] px-2 py-1 rounded border border-[#2a3144]">
                {passiveThreshold.toFixed(2)}
              </span>
            </div>
          </div>
        </div>
      </div>

      {/* Hardware Device Selection & Switcher */}
      <div className="bg-[#12141c] border border-[#1d2230] rounded-xl p-5 shadow-xs space-y-4">
        <div className="flex items-center justify-between">
          <div>
            <div className="flex items-center gap-2">
              <Video className="w-4 h-4 text-[#00e599]" />
              <h2 className="text-xs font-mono font-medium uppercase tracking-wider text-[#9aa3b8]">Camera Device Switching</h2>
            </div>
            <p className="text-xs text-[#5c657a] mt-0.5">
              Select integrated webcam, external USB sensor, or virtual capture channel.
            </p>
          </div>
        </div>

        {cameraMsg && (
          <div className={`p-3 rounded-lg text-xs font-mono flex items-center gap-2 ${
            cameraMsg.type === "success" 
              ? "bg-[#00e599]/10 text-[#00e599] border border-[#00e599]/30" 
              : "bg-[#ff3b5c]/10 text-[#ff3b5c] border border-[#ff3b5c]/30"
          }`}>
            {cameraMsg.type === "success" ? <CheckCircle2 className="w-4 h-4 shrink-0" /> : <AlertCircle className="w-4 h-4 shrink-0" />}
            <span>{cameraMsg.text}</span>
          </div>
        )}

        <div className="p-4 bg-[#090a0f] border border-[#1d2230] rounded-xl flex flex-col sm:flex-row items-start sm:items-center justify-between gap-4">
          <div className="flex items-center gap-3">
            <div className="w-10 h-10 rounded-lg bg-[#181b24] border border-[#2a3144] flex items-center justify-center text-[#00e599]">
              <Camera className="w-5 h-5" />
            </div>
            <div>
              <div className="text-xs font-semibold text-[#f3f4f8]">Active Vision Sensor</div>
              <div className="text-[11px] font-mono text-[#5c657a]">
                Currently set to Camera Index: <span className="text-[#00e599] font-bold">{String(selectedCamera)}</span>
              </div>
            </div>
          </div>

          <div className="flex items-center gap-2 w-full sm:w-auto">
            <select
              value={selectedCamera}
              onChange={(e) => {
                const val = e.target.value;
                const num = Number(val);
                setSelectedCamera(isNaN(num) ? val : num);
              }}
              className="flex-1 sm:flex-none px-3 py-2 bg-[#181b24] text-[#f3f4f8] border border-[#2a3144] rounded-lg text-xs font-mono focus:outline-none focus:border-[#00e599]"
            >
              {cameraDevices.length > 0 ? (
                cameraDevices.map((dev) => (
                  <option key={dev.index} value={dev.index}>
                    {dev.label}
                  </option>
                ))
              ) : (
                <>
                  <option value={0}>Camera 0 (Default)</option>
                  <option value={1}>Camera 1</option>
                  <option value={2}>Camera 2</option>
                </>
              )}
            </select>

            <button
              type="button"
              onClick={() => handleSwitchCamera()}
              disabled={switchingCamera}
              className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-lg text-xs font-mono font-medium text-[#090a0f] bg-[#00e599] hover:bg-[#00c985] transition-colors cursor-pointer disabled:opacity-50"
            >
              {switchingCamera ? <RefreshCw className="w-3.5 h-3.5 animate-spin" /> : <RefreshCw className="w-3.5 h-3.5" />}
              <span>{switchingCamera ? "Switching..." : "Switch Camera"}</span>
            </button>
          </div>
        </div>

        <div className="grid grid-cols-1 sm:grid-cols-3 gap-3 text-xs">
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
              <div className="text-[11px] text-[#5c657a]">Physical exit never depends on software</div>
            </div>
          </div>
        </div>
      </div>

      {/* Database Maintenance & Factory Reset Card */}
      <div className="bg-[#12141c] border border-[#1d2230] rounded-xl p-5 shadow-xs space-y-4">
        <div>
          <h2 className="text-xs font-mono font-medium uppercase tracking-wider text-[#ff3b5c]">Database Management & Reset</h2>
          <p className="text-xs text-[#5c657a] mt-0.5">
            Selectively clear biometric records, attendance check-ins, event logs, or perform a complete wipe.
          </p>
        </div>

        {dbStatus && (
          <div className="p-3 bg-[#090a0f] border border-[#2a3144] rounded-lg text-xs font-mono text-[#f3f4f8] flex items-center justify-between">
            <div className="flex items-center gap-2">
              <CheckCircle2 className="w-4 h-4 text-[#00e599]" />
              <span>{dbStatus}</span>
            </div>
            <button 
              onClick={() => setDbStatus(null)}
              className="text-[#5c657a] hover:text-[#9aa3b8]"
            >
              <X className="w-3.5 h-3.5" />
            </button>
          </div>
        )}

        <div className="grid grid-cols-1 sm:grid-cols-2 md:grid-cols-4 gap-3">
          {/* Action 1: Clear Embeddings */}
          <div className="bg-[#090a0f] border border-[#1d2230] rounded-lg p-3.5 flex flex-col justify-between space-y-3">
            <div>
              <div className="flex items-center gap-2 text-[#f3f4f8] font-medium text-xs">
                <Trash2 className="w-3.5 h-3.5 text-amber-400" />
                <span>Reset Embeddings</span>
              </div>
              <p className="text-[11px] text-[#5c657a] mt-1 leading-relaxed">
                Removes all 512-d ArcFace vectors. Preserves person profiles.
              </p>
            </div>
            <button
              onClick={handleClearEmbeddings}
              disabled={busyAction !== null}
              className="w-full py-1.5 px-2 bg-[#181b24] hover:bg-[#202532] text-amber-400 border border-amber-500/20 rounded text-xs font-mono font-medium transition-colors cursor-pointer disabled:opacity-50"
            >
              {busyAction === "embeddings" ? "Clearing..." : "Clear Embeddings"}
            </button>
          </div>

          {/* Action 2: Clear Attendance */}
          <div className="bg-[#090a0f] border border-[#1d2230] rounded-lg p-3.5 flex flex-col justify-between space-y-3">
            <div>
              <div className="flex items-center gap-2 text-[#f3f4f8] font-medium text-xs">
                <History className="w-3.5 h-3.5 text-[#9aa3b8]" />
                <span>Clear Attendance</span>
              </div>
              <p className="text-[11px] text-[#5c657a] mt-1 leading-relaxed">
                Deletes all historical attendance records from SQLite.
              </p>
            </div>
            <button
              onClick={handleClearAttendance}
              disabled={busyAction !== null}
              className="w-full py-1.5 px-2 bg-[#181b24] hover:bg-[#202532] text-[#9aa3b8] hover:text-[#f3f4f8] border border-[#2a3144] rounded text-xs font-mono font-medium transition-colors cursor-pointer disabled:opacity-50"
            >
              {busyAction === "attendance" ? "Clearing..." : "Clear Attendance"}
            </button>
          </div>

          {/* Action 3: Clear Events */}
          <div className="bg-[#090a0f] border border-[#1d2230] rounded-lg p-3.5 flex flex-col justify-between space-y-3">
            <div>
              <div className="flex items-center gap-2 text-[#f3f4f8] font-medium text-xs">
                <Activity className="w-3.5 h-3.5 text-[#9aa3b8]" />
                <span>Clear Events Log</span>
              </div>
              <p className="text-[11px] text-[#5c657a] mt-1 leading-relaxed">
                Purges recognition decisions, deny logs, and audits.
              </p>
            </div>
            <button
              onClick={handleClearEvents}
              disabled={busyAction !== null}
              className="w-full py-1.5 px-2 bg-[#181b24] hover:bg-[#202532] text-[#9aa3b8] hover:text-[#f3f4f8] border border-[#2a3144] rounded text-xs font-mono font-medium transition-colors cursor-pointer disabled:opacity-50"
            >
              {busyAction === "events" ? "Clearing..." : "Clear Events"}
            </button>
          </div>

          {/* Action 4: Factory Reset */}
          <div className="bg-[#ff3b5c]/5 border border-[#ff3b5c]/20 rounded-lg p-3.5 flex flex-col justify-between space-y-3">
            <div>
              <div className="flex items-center gap-2 text-[#ff3b5c] font-medium text-xs">
                <Trash2 className="w-3.5 h-3.5 text-[#ff3b5c]" />
                <span>Wipe & Reset Database</span>
              </div>
              <p className="text-[11px] text-[#ff3b5c]/70 mt-1 leading-relaxed">
                Complete database reset. Erases all persons, vectors, and logs.
              </p>
            </div>
            <button
              onClick={handleResetDatabase}
              disabled={busyAction !== null}
              className="w-full py-1.5 px-2 bg-[#ff3b5c]/10 hover:bg-[#ff3b5c]/20 text-[#ff3b5c] border border-[#ff3b5c]/30 rounded text-xs font-mono font-medium transition-colors cursor-pointer disabled:opacity-50"
            >
              {busyAction === "reset" ? "Wiping All..." : "Wipe Database"}
            </button>
          </div>
        </div>
      </div>
    </div>
  );
}
