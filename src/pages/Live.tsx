import { useCallback, useEffect, useRef, useState } from "react";
import { Link } from "react-router-dom";
import { api, CameraStatus, SystemStats } from "../api/client";
import {
  CameraOff,
  Check,
  DoorClosed,
  DoorOpen,
  KeyRound,
  Power,
  Radio,
  RefreshCw,
  Volume2,
  VolumeX,
  X,
} from "lucide-react";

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
  camera_id?: string;
  camera_label?: string;
}

interface LiveConfig {
  tau_attendance: number;
  tau_entry: number;
  margin_delta: number;
  passive_threshold: number;
  door_open_s: number;
  camera_index: number | string;
}

const DEFAULT_CONFIG: LiveConfig = {
  tau_attendance: 0.55,
  tau_entry: 0.65,
  margin_delta: 0.1,
  passive_threshold: 0.5,
  door_open_s: 3,
  camera_index: 0,
};

function initials(name: string | null | undefined) {
  if (!name) return "?";
  const parts = name.trim().split(/\s+/).filter(Boolean);
  if (parts.length === 0) return "?";
  return parts
    .slice(0, 2)
    .map((part) => part.charAt(0).toUpperCase())
    .join("");
}

function eventTime(ts: string) {
  if (!ts) return "—";
  const date = new Date(ts);
  if (Number.isNaN(date.getTime())) return ts;
  return date.toLocaleTimeString("en-GB", { hour12: false });
}

export default function Live() {
  const [events, setEvents] = useState<LiveEvent[]>([]);
  const [stats, setStats] = useState<SystemStats | null>(null);
  const [config, setConfig] = useState<LiveConfig | null>(null);
  const configRef = useRef<LiveConfig>(DEFAULT_CONFIG);
  const [mode, setMode] = useState<"attendance" | "entry">("attendance");
  const [switchingMode, setSwitchingMode] = useState(false);
  const [unlocking, setUnlocking] = useState(false);
  const [videoTimestamp, setVideoTimestamp] = useState<number>(Date.now());
  const wsRef = useRef<WebSocket | null>(null);

  const [cameras, setCameras] = useState<CameraStatus[]>([]);
  const [togglingCamera, setTogglingCamera] = useState<string | null>(null);

  const [gateStatus, setGateStatus] = useState<"idle" | "granted" | "denied">("idle");
  const [gatePersonName, setGatePersonName] = useState<string | null>(null);
  const [gateCamera, setGateCamera] = useState<string | null>(null);
  const [gateReason, setGateReason] = useState<string | null>(null);
  const [gateScore, setGateScore] = useState<number | null>(null);
  const [gateLiveness, setGateLiveness] = useState<number | null>(null);
  const [gateMargin, setGateMargin] = useState<number | null>(null);
  const [gateTime, setGateTime] = useState<string | null>(null);
  const gateTimeoutRef = useRef<ReturnType<typeof setTimeout> | null>(null);

  const resetGate = useCallback(() => {
    setGateStatus("idle");
    setGatePersonName(null);
    setGateCamera(null);
    setGateScore(null);
    setGateLiveness(null);
    setGateMargin(null);
    setGateReason(null);
    setGateTime(null);
  }, []);

  const [voiceEnabled, setVoiceEnabled] = useState(() => {
    return localStorage.getItem("frs_voice_enabled") !== "false";
  });
  const lastSpokenRef = useRef<{ text: string; time: number }>({
    text: "",
    time: 0,
  });

  useEffect(() => {
    configRef.current = config ?? DEFAULT_CONFIG;
  }, [config]);

  const speak = (phrase: string) => {
    if (!voiceEnabled || typeof window === "undefined" || !window.speechSynthesis) return;
    const now = Date.now();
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
      const preferred = voices.find(
        (v) => v.lang.startsWith("en") && !v.name.includes("Whisper")
      );
      if (preferred) utterance.voice = preferred;
      window.speechSynthesis.speak(utterance);
    } catch (error) {
      console.warn("Speech synthesis error:", error);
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
    api
      .getStats()
      .then((data) => {
        setStats(data);
        setMode(data.mode as "attendance" | "entry");
      })
      .catch(() => {});

    api
      .getCameras()
      .then((res) => setCameras(res.cameras))
      .catch(() => {});
  };

  useEffect(() => {
    loadStats();
    api.getConfig().then(setConfig).catch(() => {});
    const interval = setInterval(loadStats, 5000);

    const ws = new WebSocket(api.getWsUrl());
    wsRef.current = ws;

    ws.onmessage = (msg) => {
      try {
        const data: LiveEvent = JSON.parse(msg.data);
        if (data.type === "decision" || data.type === "door") {
          setEvents((prev) => [data, ...prev].slice(0, 30));

          if (data.type === "door") {
            const newState =
              data.state === "open" || data.state === "unlocked" ? "unlocked" : "locked";
            setStats((current) =>
              current ? { ...current, door_state: newState } : null
            );
            if (newState === "unlocked") {
              setGateStatus("granted");
              setGateTime(eventTime(data.ts));
            } else if (newState === "locked") {
              setGateStatus((prev) => (prev === "granted" ? "idle" : prev));
            }
          }

          if (data.type === "decision") {
            if (gateTimeoutRef.current) clearTimeout(gateTimeoutRef.current);

            if (data.decision === "allow") {
              setGateStatus("granted");
              setGatePersonName(data.person || "Registered member");
              setGateCamera(data.camera_label || data.camera_id || null);
              setGateScore(data.score ?? null);
              setGateLiveness(data.liveness ?? null);
              setGateMargin(data.margin ?? null);
              setGateTime(eventTime(data.ts));
              setGateReason("Biometric match confirmed. Relay released.");

              const personName = data.person || "Member";
              if (mode === "entry") {
                speak(`Access granted. Welcome, ${personName}.`);
              } else {
                speak(`Attendance marked for ${personName}.`);
              }

              gateTimeoutRef.current = setTimeout(
                () => resetGate(),
                (configRef.current.door_open_s ?? 3) * 1000 + 500
              );
            } else if (data.decision === "deny" || data.decision === "unknown") {
              setGateStatus("denied");
              setGatePersonName(data.person || null);
              setGateCamera(data.camera_label || data.camera_id || null);
              setGateScore(data.score ?? null);
              setGateLiveness(data.liveness ?? null);
              setGateMargin(data.margin ?? null);
              setGateTime(eventTime(data.ts));

              const cfg = configRef.current;
              const threshold = mode === "entry" ? cfg.tau_entry : cfg.tau_attendance;
              let reasonText = "Identity verification failed";
              if (data.decision === "unknown" || !data.person) {
                reasonText = "Unrecognized face";
                speak("Access denied. Face not recognized.");
              } else if (
                data.liveness !== undefined &&
                data.liveness < cfg.passive_threshold
              ) {
                reasonText = "Liveness check failed";
                speak("Liveness check failed. Please blink or turn face.");
              } else if (data.score !== undefined && data.score < threshold) {
                reasonText = "Score below cutoff threshold";
                speak("Access denied. Score below threshold.");
              } else if (
                data.margin !== undefined &&
                data.margin < cfg.margin_delta
              ) {
                reasonText = "Margin below required gap";
                speak("Access denied. Match margin too small.");
              } else {
                speak("Access denied. Verification failed.");
              }
              setGateReason(reasonText);

              gateTimeoutRef.current = setTimeout(
                () => resetGate(),
                (configRef.current.door_open_s ?? 3) * 1000 + 500
              );
            }
          }
        }
      } catch {
        /* ignore malformed messages */
      }
    };

    return () => {
      clearInterval(interval);
      if (gateTimeoutRef.current) clearTimeout(gateTimeoutRef.current);
      ws.close();
    };
  }, [mode, resetGate]);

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

  const handleToggleCamera = async (camera: CameraStatus) => {
    setTogglingCamera(camera.id);
    try {
      await api.toggleCamera(!camera.active, camera.id);
      setVideoTimestamp(Date.now());
      loadStats();
    } catch (error) {
      console.error("Failed to toggle camera:", error);
    } finally {
      setTogglingCamera(null);
    }
  };

  const handleManualUnlock = async () => {
    setUnlocking(true);
    setGateStatus("granted");
    setGatePersonName("Admin override");
    setGateCamera("Manual");
    setGateReason("Manual unlock triggered from the console");
    setGateScore(null);
    setGateLiveness(null);
    setGateMargin(null);
    setGateTime(new Date().toLocaleTimeString("en-GB", { hour12: false }));
    try {
      await api.unlockDoor();
      loadStats();
      if (gateTimeoutRef.current) clearTimeout(gateTimeoutRef.current);
      gateTimeoutRef.current = setTimeout(
        () => resetGate(),
        (configRef.current.door_open_s ?? 3) * 1000 + 500
      );
    } catch {
      /* ignore */
    } finally {
      setUnlocking(false);
    }
  };

  const cfg = config ?? DEFAULT_CONFIG;
  const threshold = mode === "entry" ? cfg.tau_entry : cfg.tau_attendance;
  const doorUnlocked =
    stats?.door_state === "open" || stats?.door_state === "unlocked";
  const isGranted = gateStatus === "granted" || doorUnlocked;
  const isDenied = gateStatus === "denied" && !doorUnlocked;
  const panelClass = `decision-panel${isGranted ? "" : isDenied ? " is-denied" : " is-idle"}`;
  const activeCameras = cameras.filter((camera) => camera.active);
  const anyCameraActive = activeCameras.length > 0;

  return (
    <div className="page">
      <div className="page-head">
        <div>
          <div className="page-kicker">
            <span className="page-index">01</span>
            <span className="kicker-rule" />
            <span>Operations</span>
          </div>
          <h1>Monitor</h1>
          <p>Simultaneous feeds, real-time recognition and entry control.</p>
        </div>
        <div className="page-actions">
          <button
            className="btn btn-ghost btn-sm"
            onClick={toggleVoice}
            aria-pressed={voiceEnabled}
          >
            {voiceEnabled ? <Volume2 className="icon" /> : <VolumeX className="icon" />}
            {voiceEnabled ? "Voice on" : "Voice off"}
          </button>
          <div className="segmented" role="group" aria-label="Recognition mode">
            <button
              className={mode === "attendance" ? "is-active" : ""}
              onClick={() => handleToggleMode("attendance")}
              disabled={switchingMode}
            >
              Attendance
            </button>
            <button
              className={mode === "entry" ? "is-active" : ""}
              onClick={() => handleToggleMode("entry")}
              disabled={switchingMode}
            >
              Entry
            </button>
          </div>
        </div>
      </div>

      <div className="monitor-grid">
        <div className="monitor-main">
          <div className="camera-wall" aria-label="Camera feeds">
            {cameras.length === 0 ? (
              <div className="camera-card is-standby">
                <div className="video camera-video is-off">
                  <div className="video-off">
                    <div className="video-off-icon">
                      <CameraOff className="icon" />
                    </div>
                    <h3>No cameras configured</h3>
                    <p>Add a camera source in System to begin monitoring.</p>
                    <Link className="btn btn-primary btn-sm" to="/settings">
                      Open settings
                    </Link>
                  </div>
                </div>
              </div>
            ) : (
              cameras.map((camera) => {
                const videoUrl = `${api.getVideoUrl(false, camera.id)}&t=${videoTimestamp}`;
                const busy = togglingCamera === camera.id;
                return (
                  <article
                    className={`camera-card${camera.active ? " is-live" : " is-standby"}`}
                    key={camera.id}
                  >
                    <header className="camera-head">
                      <div className="camera-title">
                        <i className={`dot ${camera.active ? "dot-live" : "dot-idle"}`} />
                        <strong>{camera.label}</strong>
                        {camera.entry && <span className="chip chip-neutral">Entry</span>}
                      </div>
                      <div className="camera-actions">
                        <span className="camera-meta mono">
                          {camera.id} · {camera.fps} FPS
                        </span>
                        <button
                          className="btn btn-secondary btn-sm"
                          onClick={() => handleToggleCamera(camera)}
                          disabled={busy}
                        >
                          <Power className="icon" />
                          {camera.active ? "Power off" : "Power on"}
                        </button>
                      </div>
                    </header>

                    <div className={`video camera-video${camera.active ? "" : " is-off"}`}>
                      {camera.active && (
                        <img
                          key={`${camera.id}-${videoTimestamp}`}
                          src={videoUrl}
                          alt={`${camera.label} live feed`}
                          className="video-feed"
                        />
                      )}
                      <div className="scan" aria-hidden="true" />
                      <div className="video-hud">
                        <div className="hud-top">
                          <div className="hud-stack">
                            <div className="hud-pill">
                              <i className="dot dot-rec" />
                              REC <span className="hud-sep" /> {camera.id}
                              <span className="hud-sep" /> {mode}
                            </div>
                            <div className="hud-tag">{camera.label}</div>
                          </div>
                          <div className="hud-time mono">
                            {new Date().toLocaleTimeString("en-GB", { hour12: false })}
                          </div>
                        </div>
                        <div className="hud-bottom">
                          <div className="hud-meta">
                            SCRFD · ARCFACE · 512-D
                            <br />
                            <span className={camera.active ? "hud-live" : ""}>
                              ● {camera.active ? "LIVE" : "STANDBY"}
                            </span>{" "}
                            · MJPEG
                          </div>
                          <div className="hud-meta hud-right">
                            FACES {camera.faces}
                            <br />
                            {camera.entry ? "ENTRY RELAY" : "OBSERVER"}
                          </div>
                        </div>
                      </div>
                      <div className="video-off">
                        <div className="video-off-icon">
                          <CameraOff className="icon" />
                        </div>
                        <h3>{camera.label} in standby</h3>
                        <p>
                          This camera is powered down to preserve privacy and prevent
                          continuous streaming.
                        </p>
                        <button
                          className="btn btn-primary btn-sm"
                          onClick={() => handleToggleCamera(camera)}
                          disabled={busy}
                        >
                          <Power className="icon" />
                          Turn camera on
                        </button>
                      </div>
                      <div className="video-corners" aria-hidden="true">
                        <i />
                        <i />
                        <i />
                        <i />
                      </div>
                    </div>

                    <footer className="camera-foot">
                      <span className="camera-foot-meta">
                        <i className={`dot ${camera.active ? "dot-live" : "dot-idle"}`} />
                        {camera.active
                          ? camera.has_frame
                            ? "Streaming"
                            : "Warming up"
                          : "Privacy standby"}
                      </span>
                      <span className="camera-foot-meta">
                        {camera.faces} {camera.faces === 1 ? "face" : "faces"} tracked
                      </span>
                      <button
                        className="btn btn-ghost btn-sm"
                        onClick={() => setVideoTimestamp(Date.now())}
                        disabled={!camera.active}
                      >
                        <RefreshCw className="icon" />
                        Reconnect
                      </button>
                    </footer>
                  </article>
                );
              })
            )}
          </div>

          <div className="stat-strip">
            <div className="stat">
              <span>Check-ins today</span>
              <strong className="mono">{stats?.today_attendance ?? 0}</strong>
              <small>Unique verified members</small>
            </div>
            <div className="stat">
              <span>Registered gallery</span>
              <strong className="mono">{stats?.total_people ?? 0}</strong>
              <small>Enrolled identity profiles</small>
            </div>
            <div className="stat">
              <span>Turnstile relay</span>
              <strong className={doorUnlocked ? "text-success" : undefined}>
                {doorUnlocked ? "Unlocked" : "Locked"}
              </strong>
              <small>{mode === "entry" ? "Entry camera only" : "Simulated relay"}</small>
            </div>
            <div className="stat">
              <span>Vision hardware</span>
              <strong>
                {anyCameraActive ? `${activeCameras.length}/${cameras.length} live` : "Standby"}
              </strong>
              <small>{anyCameraActive ? "Streaming to this browser" : "Privacy safe"}</small>
            </div>
          </div>
          <p className="stage-note">
            Every camera runs detection, pose validation, liveness scoring and ArcFace
            matching against one shared gallery. Video never leaves this machine.
          </p>
        </div>

        <aside className="monitor-rail" aria-label="Decision, gate and recent events">
          <section className={panelClass}>
            <div className="decision-top">
              <span className="label-inverse">Current decision</span>
              <span
                className={`chip ${
                  isGranted
                    ? "chip-success-dark"
                    : isDenied
                    ? "chip-danger-dark"
                    : "chip-idle-dark"
                }`}
              >
                {isGranted ? (
                  <>
                    <Check className="icon" /> Authorized
                  </>
                ) : isDenied ? (
                  <>
                    <X className="icon" /> Denied
                  </>
                ) : (
                  "Idle"
                )}
              </span>
            </div>

            <div className="decision-person">
              <div className="decision-avatar">{initials(gatePersonName)}</div>
              <div>
                <h2>{gatePersonName || "Awaiting subject"}</h2>
                <p>
                  {gatePersonName
                    ? `${gateCamera ? `${gateCamera} · ` : ""}${mode} · live capture`
                    : "No active decision"}
                </p>
              </div>
            </div>

            {gateScore !== null ? (
              <div className="decision-score">
                <div>
                  <strong>{gateScore.toFixed(3)}</strong>
                  <span>Cosine similarity</span>
                </div>
                <div className="meter">
                  <i style={{ width: `${Math.max(0, Math.min(100, gateScore * 100))}%` }} />
                  <b style={{ left: `${Math.max(0, Math.min(100, threshold * 100))}%` }} />
                </div>
                <div className="meter-scale">
                  <span>0.0</span>
                  <span>threshold {threshold.toFixed(2)}</span>
                  <span>1.0</span>
                </div>
              </div>
            ) : (
              <div className="decision-empty">—</div>
            )}

            <div className="decision-meta">
              <div>
                <span>Liveness</span>
                <b>{gateLiveness !== null ? gateLiveness.toFixed(2) : "—"}</b>
              </div>
              <div>
                <span>Margin</span>
                <b>{gateMargin !== null ? gateMargin.toFixed(3) : "—"}</b>
              </div>
              <div>
                <span>Time</span>
                <b>{gateTime || "—"}</b>
              </div>
            </div>
            <p className="decision-reason">
              {gateReason || "Approach any camera to verify credentials."}
            </p>
          </section>

          <section className="panel">
            <div className="panel-head">
              <h3>Simulated turnstile</h3>
              <span className={`chip ${isGranted ? "chip-success" : isDenied ? "chip-danger" : "chip-neutral"}`}>
                {isGranted ? "Unlocked" : isDenied ? "Denied" : "Locked"}
              </span>
            </div>
            <div className="gate-row">
              <div
                className={`gate-icon${isDenied ? " is-denied" : !isGranted ? " is-idle" : ""}`}
              >
                {isGranted ? (
                  <DoorOpen className="icon" />
                ) : isDenied ? (
                  <X className="icon" />
                ) : (
                  <DoorClosed className="icon" />
                )}
              </div>
              <div className="gate-copy">
                <strong>
                  {isGranted ? "Gate released" : isDenied ? "Gate held" : "Armed & secure"}
                </strong>
                <p>
                  {isGranted
                    ? `Auto-locks in ${cfg.door_open_s.toFixed(1)} s`
                    : isDenied
                    ? "Entry denied by policy"
                    : "Relay idle"}
                </p>
              </div>
              <button
                className="btn btn-secondary btn-sm"
                onClick={handleManualUnlock}
                disabled={unlocking || isGranted}
              >
                <KeyRound className="icon" />
                Manual unlock
              </button>
            </div>
            {isGranted && (
              <div className="countdown">
                <i style={{ animationDuration: `${cfg.door_open_s}s` }} />
              </div>
            )}
            <p className="panel-note">
              <i className="dot dot-idle" />
              Simulated relay · emergency exit independent
            </p>
          </section>

          <section className="panel events-panel">
            <div className="panel-head">
              <h3>Recent events</h3>
              <Link to="/events">View log →</Link>
            </div>
            <div className="events-scroll">
              {events.length === 0 ? (
                <div className="event-empty">
                  <Radio className="icon" />
                  <p>No events yet</p>
                </div>
              ) : (
                <ul className="event-list">
                  {events.slice(0, 12).map((event, index) => {
                    const isDoor = event.type === "door";
                    const isAllow = event.decision === "allow";
                    const isDeny = event.decision === "deny" || event.decision === "unknown";
                    const name = isDoor
                      ? "Turnstile relay"
                      : event.person || "Unidentified face";
                    return (
                      <li className="event-row" key={`${event.ts}-${index}`}>
                        <span className="event-avatar">
                          {isDoor ? "↔" : initials(event.person)}
                        </span>
                        <div className="event-main">
                          <strong>{name}</strong>
                          <small>
                            {eventTime(event.ts)} ·{" "}
                            {isDoor ? "Door" : event.camera_label || event.mode || "decision"}
                          </small>
                        </div>
                        <span
                          className={`chip ${
                            isDoor
                              ? event.state === "open" || event.state === "unlocked"
                                ? "chip-success"
                                : "chip-neutral"
                              : isAllow
                              ? "chip-success"
                              : isDeny
                              ? "chip-danger"
                              : "chip-warning"
                          }`}
                        >
                          {isDoor
                            ? event.state === "open" || event.state === "unlocked"
                              ? "Open"
                              : "Locked"
                            : isAllow
                            ? "Allow"
                            : isDeny
                            ? "Deny"
                            : "Gating"}
                        </span>
                        <b className="event-score">
                          {event.score !== undefined && event.score !== null
                            ? event.score.toFixed(3)
                            : "—"}
                        </b>
                      </li>
                    );
                  })}
                </ul>
              )}
            </div>
          </section>
        </aside>
      </div>
    </div>
  );
}
