import React, { useState, useEffect, useRef } from "react";
import { api, SystemStats } from "../api/client";
import { 
  Camera, 
  CameraOff,
  Users, 
  CalendarCheck2, 
  DoorClosed, 
  DoorOpen, 
  CheckCircle2, 
  XCircle, 
  AlertCircle, 
  Radio, 
  RefreshCw,
  KeyRound,
  ShieldCheck,
  Activity,
  Power,
  Volume2,
  VolumeX
} from "lucide-react";
import SimulatedGate from "../components/SimulatedGate";

interface LiveEvent {
  type: string;
  ts: string;
  mode: string;
  person?: string | null;
  decision?: string;
  score?: number;
  margin?: number;
  liveness?: number;
  state?: string;
}

export default function Live() {
  const [events, setEvents] = useState<LiveEvent[]>([]);
  const [stats, setStats] = useState<SystemStats | null>(null);
  const [mode, setMode] = useState<string>("attendance");
  const [switchingMode, setSwitchingMode] = useState<boolean>(false);
  const [unlocking, setUnlocking] = useState<boolean>(false);
  const [videoTimestamp, setVideoTimestamp] = useState<number>(Date.now());
  const wsRef = useRef<WebSocket | null>(null);

  // Camera Power Switch State
  const [cameraActive, setCameraActive] = useState<boolean>(false);
  const [togglingCamera, setTogglingCamera] = useState<boolean>(false);
  const [cameraDevices, setCameraDevices] = useState<Array<{ index: number | string; label: string }>>([]);
  const [selectedCamera, setSelectedCamera] = useState<number | string>(0);

  // Simulated Gate Reactive State
  const [gateStatus, setGateStatus] = useState<"idle" | "granted" | "denied">("idle");
  const [gatePersonName, setGatePersonName] = useState<string | null>(null);
  const [gatePersonId, setGatePersonId] = useState<string | null>(null);
  const [gateReason, setGateReason] = useState<string | null>(null);
  const [gateScore, setGateScore] = useState<number | null>(null);
  const gateTimeoutRef = useRef<NodeJS.Timeout | null>(null);

  // Voice Audio Feedback State
  const [voiceEnabled, setVoiceEnabled] = useState<boolean>(() => {
    return localStorage.getItem("frs_voice_enabled") !== "false";
  });
  const lastSpokenRef = useRef<{ text: string; time: number }>({ text: "", time: 0 });

  const speak = (phrase: string) => {
    if (!voiceEnabled || typeof window === "undefined" || !window.speechSynthesis) return;
    const now = Date.now();
    // Debounce duplicate speech announcement within 3.5 seconds
    if (now - lastSpokenRef.current.time < 3500 && lastSpokenRef.current.text === phrase) {
      return;
    }
    lastSpokenRef.current = { text: phrase, time: now };

    try {
      window.speechSynthesis.cancel();
      const utterance = new SpeechSynthesisUtterance(phrase);
      utterance.rate = 1.05;
      utterance.pitch = 1.0;
      utterance.volume = 0.95;
      const voices = window.speechSynthesis.getVoices();
      const preferred = voices.find(v => v.lang.startsWith("en") && !v.name.includes("Whisper"));
      if (preferred) utterance.voice = preferred;
      window.speechSynthesis.speak(utterance);
    } catch (e) {
      console.warn("Speech synthesis error:", e);
    }
  };

  const toggleVoice = () => {
    const next = !voiceEnabled;
    setVoiceEnabled(next);
    localStorage.setItem("frs_voice_enabled", String(next));
    if (next) {
      speak("Voice announcements active.");
    } else {
      window.speechSynthesis?.cancel();
    }
  };

  const loadStats = () => {
    api.getStats().then((data) => {
      setStats(data);
      setMode(data.mode);
      if (data.camera_active !== undefined) {
        setCameraActive(data.camera_active);
      }
    }).catch(() => {});

    api.getCameraDevices().then((res) => {
      if (res.devices && res.devices.length > 0) {
        setCameraDevices(res.devices);
      }
      if (res.current_index !== undefined) {
        setSelectedCamera(res.current_index);
      }
    }).catch(() => {});
  };

  const handleSwitchCamera = async (newIdx: number | string) => {
    try {
      const res = await api.switchCamera(newIdx);
      setSelectedCamera(res.index);
      setVideoTimestamp(Date.now());
      loadStats();
    } catch (err) {
      console.error("Failed to switch camera:", err);
    }
  };

  useEffect(() => {
    loadStats();
    const interval = setInterval(loadStats, 5000);

    const ws = new WebSocket(api.getWsUrl());
    wsRef.current = ws;

    ws.onmessage = (msg) => {
      try {
        const data: LiveEvent = JSON.parse(msg.data);
        if (data.type === "decision" || data.type === "door") {
          setEvents((prev) => [data, ...prev].slice(0, 30));

          if (data.type === "door") {
            const newState = (data.state === "open" || data.state === "unlocked") ? "unlocked" : "locked";
            setStats((s) => s ? { ...s, door_state: newState } : null);
            if (newState === "unlocked") {
              setGateStatus("granted");
            } else if (newState === "locked") {
              setGateStatus((prev) => (prev === "granted" ? "idle" : prev));
            }
          }

          if (data.type === "decision") {
            if (gateTimeoutRef.current) clearTimeout(gateTimeoutRef.current);

            if (data.decision === "allow") {
              setGateStatus("granted");
              setGatePersonName(data.person || "Registered Member");
              setGatePersonId(data.person || null);
              setGateScore(data.score ?? null);
              setGateReason("Biometric Feature Vector Matched");

              // Spoken audio feedback
              const personName = data.person || "Member";
              if (mode === "entry") {
                speak(`Access granted. Welcome, ${personName}.`);
              } else {
                speak(`Attendance marked for ${personName}.`);
              }

              // Reset back to idle after door cycle (3.5s)
              gateTimeoutRef.current = setTimeout(() => {
                setGateStatus("idle");
              }, 3500);
            } else if (data.decision === "deny" || data.decision === "unknown") {
              setGateStatus("denied");
              setGatePersonName(data.person || null);
              setGatePersonId(data.person || null);
              setGateScore(data.score ?? null);

              let reasonText = "Identity Verification Failed";
              if (data.decision === "unknown" || !data.person) {
                reasonText = "Unrecognized Face (Not Enrolled)";
                speak("Access denied. Face not recognized.");
              } else if (data.liveness !== undefined && data.liveness < 0.5) {
                reasonText = "Passive Liveness Spoof Challenge Failed";
                speak("Liveness check failed. Please blink or turn face.");
              } else if (data.score !== undefined && data.score < 0.35) {
                reasonText = "Confidence Below Minimum Cutoff Threshold";
                speak("Access denied. Score below threshold.");
              } else {
                speak("Access denied. Verification failed.");
              }
              setGateReason(reasonText);

              // Reset back to idle after 3.5s
              gateTimeoutRef.current = setTimeout(() => {
                setGateStatus("idle");
              }, 3500);
            }
          }
        }
      } catch {
        /* ignore */
      }
    };

    return () => {
      clearInterval(interval);
      if (gateTimeoutRef.current) clearTimeout(gateTimeoutRef.current);
      ws.close();
    };
  }, []);

  const handleToggleMode = async (targetMode: "attendance" | "entry") => {
    if (mode === targetMode || switchingMode) return;
    setSwitchingMode(true);
    try {
      await api.setMode(targetMode);
      setMode(targetMode);
      loadStats();
    } finally {
      setSwitchingMode(false);
    }
  };

  const handleToggleCamera = async () => {
    setTogglingCamera(true);
    try {
      const res = await api.toggleCamera(!cameraActive);
      setCameraActive(res.active);
      setVideoTimestamp(Date.now());
      loadStats();
    } catch (err) {
      console.error("Failed to toggle camera:", err);
    } finally {
      setTogglingCamera(false);
    }
  };

  const handleManualUnlock = async () => {
    setUnlocking(true);
    setGateStatus("granted");
    setGatePersonName("Admin Override Pulse");
    setGatePersonId("admin_manual");
    setGateReason("Manual Pulse Trigger via Dashboard");
    try {
      await api.unlockDoor();
      loadStats();
      if (gateTimeoutRef.current) clearTimeout(gateTimeoutRef.current);
      gateTimeoutRef.current = setTimeout(() => {
        setGateStatus("idle");
      }, 3500);
    } catch {
      /* ignore */
    } finally {
      setUnlocking(false);
    }
  };

  const getDecisionBadge = (decision?: string) => {
    switch (decision?.toLowerCase()) {
      case "allow":
        return (
          <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded text-[11px] font-mono font-medium bg-[#00e599]/10 text-[#00e599] border border-[#00e599]/30">
            <CheckCircle2 className="w-3 h-3" />
            ALLOW
          </span>
        );
      case "deny":
        return (
          <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded text-[11px] font-mono font-medium bg-[#ff3b5c]/10 text-[#ff3b5c] border border-[#ff3b5c]/30">
            <XCircle className="w-3 h-3" />
            DENY
          </span>
        );
      case "gating":
        return (
          <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded text-[11px] font-mono font-medium bg-[#ffb020]/10 text-[#ffb020] border border-[#ffb020]/30">
            <AlertCircle className="w-3 h-3" />
            GATING
          </span>
        );
      case "liveness":
        return (
          <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded text-[11px] font-mono font-medium bg-sky-500/10 text-sky-400 border border-sky-500/30">
            <Radio className="w-3 h-3" />
            LIVENESS
          </span>
        );
      default:
        return (
          <span className="px-2 py-0.5 rounded text-[11px] font-mono font-medium bg-[#181b24] text-[#9aa3b8] border border-[#2a3144] uppercase">
            {decision || "SCANNING"}
          </span>
        );
    }
  };

  return (
    <div className="space-y-5">
      {/* Top Header & Operational Mode Controls */}
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4 pb-2 border-b border-[#1d2230]">
        <div>
          <div className="flex items-center gap-2.5">
            <h1 className="text-lg font-semibold tracking-tight text-[#f3f4f8]">
              Live Vision Monitor
            </h1>
            <span className={`inline-flex items-center gap-1.5 px-2 py-0.5 rounded text-[11px] font-mono font-medium border ${
              cameraActive
                ? "bg-[#00e599]/10 text-[#00e599] border-[#00e599]/30"
                : "bg-[#181b24] text-[#9aa3b8] border-[#2a3144]"
            }`}>
              <span className={`w-1.5 h-1.5 rounded-full ${cameraActive ? "bg-[#00e599] animate-pulse" : "bg-[#5c657a]"}`}></span>
              {cameraActive ? "STREAM ACTIVE" : "CAMERA STANDBY"}
            </span>
          </div>
          <p className="text-xs text-[#9aa3b8] mt-0.5">
            {cameraActive 
              ? "SCRFD face detector, pose angle validation, ArcFace feature extraction, and simulated barrier relay."
              : "Camera hardware is currently powered down. Use the switch below to turn on the vision sensor."}
          </p>
        </div>

        {/* Action Controls: Voice Feedback Toggle & Segmented Mode Selector */}
        <div className="flex items-center gap-2">
          <button
            onClick={toggleVoice}
            className={`inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-mono font-medium border transition-all cursor-pointer ${
              voiceEnabled 
                ? "bg-[#00e599]/10 text-[#00e599] border-[#00e599]/30 hover:bg-[#00e599]/20" 
                : "bg-[#181b24] text-[#5c657a] border-[#2a3144] hover:text-[#9aa3b8]"
            }`}
            title={voiceEnabled ? "Mute Voice Announcements" : "Enable Voice Announcements"}
          >
            {voiceEnabled ? <Volume2 className="w-3.5 h-3.5 text-[#00e599]" /> : <VolumeX className="w-3.5 h-3.5" />}
            <span>{voiceEnabled ? "Voice: Active" : "Voice: Muted"}</span>
          </button>

          {/* Segmented Mode Selector */}
          <div className="flex items-center bg-[#12141c] border border-[#1d2230] p-1 rounded-lg">
            <button
              onClick={() => handleToggleMode("attendance")}
              disabled={switchingMode}
              className={`px-3 py-1.5 rounded-md text-xs font-mono font-medium transition-colors cursor-pointer ${
                mode === "attendance"
                  ? "bg-[#181b24] text-[#f3f4f8] border border-[#2a3144] shadow-xs"
                  : "text-[#9aa3b8] hover:text-[#f3f4f8]"
              }`}
            >
              Attendance Mode (τ=0.35)
            </button>
            <button
              onClick={() => handleToggleMode("entry")}
              disabled={switchingMode}
              className={`px-3 py-1.5 rounded-md text-xs font-mono font-medium transition-colors cursor-pointer ${
                mode === "entry"
                  ? "bg-[#181b24] text-[#f3f4f8] border border-[#2a3144] shadow-xs"
                  : "text-[#9aa3b8] hover:text-[#f3f4f8]"
              }`}
            >
              Entry Access Mode (τ=0.50)
            </button>
          </div>
        </div>
      </div>

      {/* CORE FEATURE: Dedicated Real-Time Simulated Gate Status Console */}
      <SimulatedGate
        status={gateStatus}
        doorState={(stats?.door_state === "open" || stats?.door_state === "unlocked") ? "unlocked" : "locked"}
        personName={gatePersonName}
        personId={gatePersonId}
        reason={gateReason}
        score={gateScore}
        onManualUnlock={handleManualUnlock}
        unlocking={unlocking}
      />

      {/* Operational KPI Telemetry Strip */}
      <div className="grid grid-cols-2 md:grid-cols-4 gap-3">
        <div className="bg-[#12141c] border border-[#1d2230] rounded-xl p-3.5">
          <div className="flex items-center justify-between text-[#9aa3b8]">
            <span className="text-[11px] font-medium uppercase tracking-wider">Today's Check-ins</span>
            <CalendarCheck2 className="w-3.5 h-3.5 text-[#5c657a]" />
          </div>
          <div className="text-xl font-semibold font-mono text-[#f3f4f8] mt-1 tabular-nums">
            {stats?.today_attendance ?? "0"}
          </div>
          <span className="text-[10px] text-[#5c657a]">Unique verified members</span>
        </div>

        <div className="bg-[#12141c] border border-[#1d2230] rounded-xl p-3.5">
          <div className="flex items-center justify-between text-[#9aa3b8]">
            <span className="text-[11px] font-medium uppercase tracking-wider">Registered Gallery</span>
            <Users className="w-3.5 h-3.5 text-[#5c657a]" />
          </div>
          <div className="text-xl font-semibold font-mono text-[#f3f4f8] mt-1 tabular-nums">
            {stats?.total_people ?? "0"}
          </div>
          <span className="text-[10px] text-[#5c657a]">Enrolled identity profiles</span>
        </div>

        <div className="bg-[#12141c] border border-[#1d2230] rounded-xl p-3.5">
          <div className="flex items-center justify-between text-[#9aa3b8]">
            <span className="text-[11px] font-medium uppercase tracking-wider">Turnstile Relay</span>
            {stats?.door_state === "open" || stats?.door_state === "unlocked" ? (
              <DoorOpen className="w-3.5 h-3.5 text-[#00e599]" />
            ) : (
              <DoorClosed className="w-3.5 h-3.5 text-[#5c657a]" />
            )}
          </div>
          <div className="text-xl font-semibold font-mono mt-1 flex items-center gap-2">
            {stats?.door_state === "open" || stats?.door_state === "unlocked" ? (
              <span className="text-[#00e599]">UNLOCKED</span>
            ) : (
              <span className="text-[#9aa3b8]">LOCKED</span>
            )}
          </div>
          <span className="text-[10px] text-[#5c657a]">
            {mode === "entry" ? "Strict biometric challenge" : "Passive attendance capture"}
          </span>
        </div>

        <div className="bg-[#12141c] border border-[#1d2230] rounded-xl p-3.5">
          <div className="flex items-center justify-between text-[#9aa3b8]">
            <span className="text-[11px] font-medium uppercase tracking-wider">Vision Hardware</span>
            <Camera className={`w-3.5 h-3.5 ${cameraActive ? "text-[#00e599]" : "text-[#5c657a]"}`} />
          </div>
          <div className="text-xs font-semibold text-[#f3f4f8] mt-1 truncate">
            {cameraActive ? `Camera Device (Index ${selectedCamera})` : "Sensor Standby (Off)"}
          </div>
          <span className="text-[10px] font-mono text-[#5c657a]">
            {cameraActive ? "640×480 • 30 FPS • Active" : "Unmounted • Privacy Safe"}
          </span>
        </div>
      </div>

      {/* Main Grid: Video Stream (8 cols) + Real-Time Feed (4 cols) */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-5">
        {/* Live Camera Stream */}
        <div className="lg:col-span-8 bg-[#12141c] border border-[#1d2230] rounded-xl p-4 flex flex-col">
          <div className="flex flex-wrap items-center justify-between gap-2 mb-3">
            <div className="flex items-center gap-2">
              <Camera className={`w-4 h-4 ${cameraActive ? "text-[#00e599]" : "text-[#5c657a]"}`} />
              <h2 className="text-xs font-medium uppercase tracking-wider text-[#9aa3b8]">Live Video Stream</h2>
            </div>
            
            {/* Camera Controls: Device Switch + Power + Reconnect */}
            <div className="flex items-center gap-2">
              {/* Camera Device Selector Dropdown */}
              <select
                value={selectedCamera}
                onChange={(e) => {
                  const val = e.target.value;
                  const num = Number(val);
                  handleSwitchCamera(isNaN(num) ? val : num);
                }}
                className="px-2 py-1 bg-[#181b24] text-[#9aa3b8] hover:text-[#f3f4f8] border border-[#2a3144] rounded-md text-xs font-mono focus:outline-none focus:border-[#00e599] cursor-pointer"
                title="Switch active camera sensor"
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

              {/* Camera Hardware Power Switch */}
              <button
                onClick={handleToggleCamera}
                disabled={togglingCamera}
                className={`inline-flex items-center gap-2 px-2.5 py-1 rounded-md text-xs font-mono font-medium border transition-all cursor-pointer ${
                  cameraActive
                    ? "bg-[#00e599]/15 text-[#00e599] border-[#00e599]/40 shadow-xs"
                    : "bg-[#181b24] text-[#9aa3b8] hover:text-[#f3f4f8] border-[#2a3144]"
                }`}
                title={cameraActive ? "Click to turn off camera hardware" : "Click to power on camera hardware"}
              >
                <Power className={`w-3 h-3 ${cameraActive ? "text-[#00e599]" : "text-[#5c657a]"}`} />
                <span>{cameraActive ? "Camera ON" : "Camera OFF"}</span>
                {/* Visual Toggle Pill Indicator */}
                <div className={`w-6 h-3.5 rounded-full p-0.5 border flex items-center transition-colors ${
                  cameraActive ? "bg-[#00e599]/30 border-[#00e599]/50 justify-end" : "bg-[#090a0f] border-[#2a3144] justify-start"
                }`}>
                  <div className={`w-2 h-2 rounded-full ${cameraActive ? "bg-[#00e599]" : "bg-[#5c657a]"}`} />
                </div>
              </button>

              {cameraActive && (
                <button
                  onClick={() => setVideoTimestamp(Date.now())}
                  className="inline-flex items-center gap-1.5 px-2.5 py-1 text-xs font-mono text-[#9aa3b8] hover:text-[#f3f4f8] hover:bg-[#181b24] border border-[#2a3144] rounded-md transition-colors cursor-pointer"
                  title="Reconnect MJPEG stream"
                >
                  <RefreshCw className="w-3 h-3" />
                  <span>Reconnect</span>
                </button>
              )}
            </div>
          </div>

          {/* Video Viewport: Live feed vs Standby Panel */}
          <div className="relative rounded-lg overflow-hidden bg-black aspect-[4/3] flex items-center justify-center border border-[#1d2230]">
            {cameraActive ? (
              <>
                <img
                  key={videoTimestamp}
                  src={`${api.getVideoUrl()}${api.getVideoUrl().includes("?") ? "&" : "?"}t=${videoTimestamp}`}
                  alt="Live video feed"
                  className="w-full h-full object-contain"
                />
                {/* Monitor Header Overlay */}
                <div className="absolute top-2.5 left-2.5 bg-black/80 backdrop-blur-xs px-2.5 py-1 rounded text-[10px] font-mono text-[#f3f4f8] flex items-center gap-2 border border-white/10">
                  <span className="w-1.5 h-1.5 rounded-full bg-[#00e599] animate-pulse"></span>
                  <span>CAM 01</span>
                  <span className="text-[#5c657a]">|</span>
                  <span className="uppercase text-[#00e599]">{mode}</span>
                </div>
              </>
            ) : (
              <div className="flex flex-col items-center justify-center p-6 text-center select-none bg-[#090a0f] w-full h-full">
                <div className="w-12 h-12 rounded-xl bg-[#12141c] border border-[#2a3144] flex items-center justify-center text-[#5c657a] mb-3 shadow-xs">
                  <CameraOff className="w-6 h-6 stroke-[1.8]" />
                </div>
                <h3 className="text-xs font-semibold text-[#f3f4f8] tracking-tight">Vision Sensor in Standby</h3>
                <p className="text-[11px] text-[#9aa3b8] mt-1 max-w-sm leading-relaxed">
                  Webcam hardware is unmounted and powered down to preserve physical privacy and prevent continuous background streaming.
                </p>
                <button
                  onClick={handleToggleCamera}
                  disabled={togglingCamera}
                  className="mt-3.5 inline-flex items-center gap-1.5 px-3.5 py-1.5 bg-[#f3f4f8] hover:bg-white text-[#090a0f] rounded-lg text-xs font-mono font-medium shadow-xs transition-colors cursor-pointer"
                >
                  <Power className="w-3.5 h-3.5 text-[#00e599]" />
                  <span>Turn Camera ON</span>
                </button>
                <span className="text-[10px] font-mono text-[#5c657a] mt-2">
                  Click to open webcam sensor (index 0)
                </span>
              </div>
            )}
          </div>

          <p className="text-[11px] text-[#5c657a] mt-2.5">
            Single-camera inference loop processes SCRFD detection, pose/yaw, passive anti-spoofing, and ArcFace embeddings per frame.
          </p>
        </div>

        {/* Real-time Recognition Stream */}
        <div className="lg:col-span-4 bg-[#12141c] border border-[#1d2230] rounded-xl p-4 flex flex-col">
          <div className="flex items-center justify-between mb-3">
            <div className="flex items-center gap-2">
              <Activity className="w-4 h-4 text-[#9aa3b8]" />
              <h2 className="text-xs font-medium uppercase tracking-wider text-[#9aa3b8]">Live Activity Log</h2>
            </div>
            <span className="text-[11px] font-mono text-[#5c657a]">
              {events.length} events
            </span>
          </div>

          <div className="flex-1 space-y-2 overflow-y-auto max-h-[460px] pr-1">
            {events.length === 0 ? (
              <div className="h-60 flex flex-col items-center justify-center text-center p-6 border border-dashed border-[#1d2230] rounded-lg">
                <Radio className="w-6 h-6 text-[#5c657a] animate-pulse mb-2" />
                <p className="text-xs font-medium text-[#9aa3b8]">
                  {cameraActive ? "Waiting for face detections..." : "Camera is currently standby"}
                </p>
                <p className="text-[11px] text-[#5c657a] mt-1 max-w-[200px]">
                  {cameraActive 
                    ? "Face presentation in front of the camera will log decisions here."
                    : "Power on camera to start biometric detection."}
                </p>
              </div>
            ) : (
              events.map((ev, i) => {
                const isAllow = ev.decision === "allow";
                const isDeny = ev.decision === "deny";
                return (
                  <div
                    key={i}
                    className="p-2.5 rounded-lg border border-[#1d2230] bg-[#090a0f] hover:bg-[#181b24] transition-colors text-xs space-y-1.5"
                  >
                    <div className="flex items-center justify-between gap-2">
                      <div className="font-medium text-[#f3f4f8] truncate flex items-center gap-2">
                        <div className="w-5 h-5 rounded bg-[#181b24] text-[#9aa3b8] border border-[#2a3144] flex items-center justify-center text-[10px] font-bold">
                          {ev.person ? ev.person.charAt(0).toUpperCase() : "?"}
                        </div>
                        <span className="truncate">{ev.person || "Unidentified Face"}</span>
                      </div>
                      {getDecisionBadge(ev.decision)}
                    </div>

                    <div className="pt-1.5 border-t border-[#1d2230] grid grid-cols-2 gap-2 text-[10px] text-[#9aa3b8] font-mono">
                      <div>
                        Score:{" "}
                        <span className={`font-semibold tabular-nums ${isAllow ? "text-[#00e599]" : isDeny ? "text-[#ff3b5c]" : "text-[#f3f4f8]"}`}>
                          {ev.score !== undefined ? ev.score.toFixed(3) : "—"}
                        </span>
                      </div>
                      <div>
                        Liveness:{" "}
                        <span className="text-[#f3f4f8] font-medium tabular-nums">
                          {ev.liveness !== undefined ? ev.liveness.toFixed(2) : "—"}
                        </span>
                      </div>
                    </div>

                    <div className="text-[10px] text-[#5c657a] flex items-center justify-between font-mono">
                      <span>{ev.ts}</span>
                      <span className="capitalize">{ev.mode}</span>
                    </div>
                  </div>
                );
              })
            )}
          </div>
        </div>
      </div>
    </div>
  );
}
