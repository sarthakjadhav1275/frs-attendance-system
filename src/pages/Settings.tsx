import { CSSProperties, MouseEvent, useEffect, useState } from "react";
import {
  api,
  CameraStatus,
  EmbeddingAuditResult,
  SystemStats,
} from "../api/client";
import {
  Activity,
  AlertCircle,
  Check,
  Download,
  History,
  Power,
  RotateCcw,
  Save,
  Trash2,
  X,
} from "lucide-react";

const SECTIONS = [
  { id: "sys-mode", num: "01", label: "Operating mode" },
  { id: "sys-recognition", num: "02", label: "Recognition" },
  { id: "sys-camera", num: "03", label: "Camera" },
  { id: "sys-data", num: "04", label: "Data" },
  { id: "sys-security", num: "05", label: "Security" },
];

type NoticeType = "success" | "error";

interface NoticeState {
  type: NoticeType;
  text: string;
}

function Notice({
  notice,
  onClose,
}: {
  notice: NoticeState;
  onClose?: () => void;
}) {
  return (
    <div className={`notice ${notice.type === "success" ? "notice-success" : "notice-error"}`}>
      {notice.type === "success" ? (
        <Check className="icon" />
      ) : (
        <AlertCircle className="icon" />
      )}
      <span>{notice.text}</span>
      {onClose && (
        <button className="notice-close" onClick={onClose} aria-label="Dismiss">
          <X className="icon" />
        </button>
      )}
    </div>
  );
}

function fillStyle(value: number, min: number, max: number): CSSProperties {
  const percent = Math.max(0, Math.min(100, ((value - min) / (max - min)) * 100));
  return { "--fill": `${percent}%` } as CSSProperties;
}

export default function Settings() {
  const [mode, setMode] = useState("");
  const [modeSaving, setModeSaving] = useState(false);
  const [modeNotice, setModeNotice] = useState<NoticeState | null>(null);

  const [tauAttendance, setTauAttendance] = useState<number>(0.55);
  const [tauEntry, setTauEntry] = useState<number>(0.65);
  const [marginDelta, setMarginDelta] = useState<number>(0.1);
  const [passiveThreshold, setPassiveThreshold] = useState<number>(0.5);
  const [thresholdSaving, setThresholdSaving] = useState(false);
  const [thresholdNotice, setThresholdNotice] = useState<NoticeState | null>(null);

  const [cameras, setCameras] = useState<CameraStatus[]>([]);
  const [busyCamera, setBusyCamera] = useState<string | null>(null);
  const [cameraNotice, setCameraNotice] = useState<NoticeState | null>(null);

  const [stats, setStats] = useState<SystemStats | null>(null);
  const [audit, setAudit] = useState<EmbeddingAuditResult | null>(null);
  const [dbNotice, setDbNotice] = useState<NoticeState | null>(null);
  const [busyAction, setBusyAction] = useState<string | null>(null);
  const [exporting, setExporting] = useState(false);

  const [activeSection, setActiveSection] = useState("sys-mode");

  const loadCounts = () => {
    api.getStats().then(setStats).catch(() => {});
    api.getEmbeddingAudit().then(setAudit).catch(() => {});
  };

  const loadSettings = async () => {
    try {
      const modeRes = await api.getMode();
      setMode(modeRes.mode);

      const cfgRes = await api.getConfig();
      if (cfgRes) {
        setTauAttendance(Number(cfgRes.tau_attendance) || 0.55);
        setTauEntry(Number(cfgRes.tau_entry) || 0.65);
        setMarginDelta(Number(cfgRes.margin_delta) || 0.1);
        setPassiveThreshold(Number(cfgRes.passive_threshold) || 0.5);
      }

      try {
        const camRes = await api.getCameras();
        setCameras(camRes.cameras || []);
      } catch {
        setCameras([]);
      }
    } catch (err) {
      console.error("Failed to load settings:", err);
    }
  };

  useEffect(() => {
    loadSettings();
    loadCounts();
  }, []);

  useEffect(() => {
    const updateActiveSection = () => {
      const atBottom =
        window.innerHeight + window.scrollY >=
        document.documentElement.scrollHeight - 8;
      if (atBottom) {
        setActiveSection(SECTIONS[SECTIONS.length - 1].id);
        return;
      }

      let current = SECTIONS[0].id;
      for (const section of SECTIONS) {
        const element = document.getElementById(section.id);
        if (element && element.getBoundingClientRect().top <= 150) {
          current = section.id;
        }
      }
      setActiveSection(current);
    };

    updateActiveSection();
    window.addEventListener("scroll", updateActiveSection, { passive: true });
    window.addEventListener("resize", updateActiveSection);
    return () => {
      window.removeEventListener("scroll", updateActiveSection);
      window.removeEventListener("resize", updateActiveSection);
    };
  }, []);

  const goToSection = (event: MouseEvent<HTMLAnchorElement>, id: string) => {
    event.preventDefault();
    setActiveSection(id);
    document.getElementById(id)?.scrollIntoView({ behavior: "smooth", block: "start" });
  };

  const handleModeChange = async (newMode: string) => {
    if (modeSaving || mode === newMode) return;
    setModeSaving(true);
    setModeNotice(null);
    try {
      await api.setMode(newMode);
      setMode(newMode);
    } catch (err: any) {
      setModeNotice({
        type: "error",
        text: err.response?.data?.detail || "Failed to change operating mode.",
      });
    } finally {
      setModeSaving(false);
      loadSettings();
    }
  };

  const setConfigUpdate = (config: any) => {
    if (config) {
      if (config.tau_attendance !== undefined)
        setTauAttendance(Number(config.tau_attendance));
      if (config.tau_entry !== undefined) setTauEntry(Number(config.tau_entry));
      if (config.margin_delta !== undefined)
        setMarginDelta(Number(config.margin_delta));
      if (config.passive_threshold !== undefined)
        setPassiveThreshold(Number(config.passive_threshold));
    }
  };

  const handleSaveThresholds = async () => {
    setThresholdSaving(true);
    setThresholdNotice(null);
    try {
      const res = await api.updateThresholds({
        tau_attendance: tauAttendance,
        tau_entry: tauEntry,
        margin_delta: marginDelta,
        passive_threshold: passiveThreshold,
      });
      setConfigUpdate(res.config);
      setThresholdNotice({ type: "success", text: "Thresholds saved." });
    } catch (err: any) {
      const detail = err.response?.data?.detail || "Failed to update thresholds";
      setThresholdNotice({ type: "error", text: detail });
    } finally {
      setThresholdSaving(false);
    }
  };

  const handleResetDefaults = () => {
    setTauAttendance(0.55);
    setTauEntry(0.65);
    setMarginDelta(0.1);
    setPassiveThreshold(0.5);
    setThresholdNotice({
      type: "success",
      text: "Form reset to calibrated defaults. Click Save changes to apply.",
    });
  };

  const handleToggleCamera = async (cameraId: string, active: boolean) => {
    setBusyCamera(cameraId);
    setCameraNotice(null);
    try {
      const res = await api.toggleCamera(active, cameraId);
      setCameras((prev) =>
        prev.map((camera) =>
          camera.id === cameraId ? { ...camera, active: res.active } : camera
        )
      );
      setCameraNotice({
        type: active && !res.active ? "error" : "success",
        text: res.message || `${cameraId} ${res.active ? "started" : "stopped"}.`,
      });
      const camRes = await api.getCameras();
      setCameras(camRes.cameras || []);
    } catch (err: any) {
      const detail =
        err.response?.data?.detail || "Failed to change camera state.";
      setCameraNotice({ type: "error", text: detail });
    } finally {
      setBusyCamera(null);
    }
  };

  const handleExportAttendance = async () => {
    setExporting(true);
    setDbNotice(null);
    try {
      const blob = await api.exportAttendanceCsv();
      const url = URL.createObjectURL(blob);
      const anchor = document.createElement("a");
      anchor.href = url;
      anchor.download = "attendance_all.csv";
      anchor.click();
      URL.revokeObjectURL(url);
    } catch {
      setDbNotice({ type: "error", text: "Failed to export attendance CSV." });
    } finally {
      setExporting(false);
    }
  };

  const handleClearEmbeddings = async () => {
    if (
      !window.confirm(
        "Are you sure you want to clear ALL registered face embeddings? You will need to re-enroll faces."
      )
    ) {
      return;
    }
    setBusyAction("embeddings");
    setDbNotice(null);
    try {
      const res = await api.clearAllEmbeddings();
      setDbNotice({
        type: "success",
        text: res.message || "Face embeddings cleared.",
      });
      loadCounts();
    } catch {
      setDbNotice({ type: "error", text: "Failed to clear face embeddings." });
    } finally {
      setBusyAction(null);
    }
  };

  const handleClearAttendance = async () => {
    if (!window.confirm("Clear all attendance check-in records? This cannot be undone.")) {
      return;
    }
    setBusyAction("attendance");
    setDbNotice(null);
    try {
      const res = await api.clearAttendance();
      setDbNotice({
        type: "success",
        text: res.message || "Attendance history cleared.",
      });
      loadCounts();
    } catch {
      setDbNotice({
        type: "error",
        text: "Failed to clear attendance history.",
      });
    } finally {
      setBusyAction(null);
    }
  };

  const handleClearEvents = async () => {
    if (!window.confirm("Clear all security audit and decision logs?")) {
      return;
    }
    setBusyAction("events");
    setDbNotice(null);
    try {
      const res = await api.clearEvents();
      setDbNotice({
        type: "success",
        text: res.message || "Decision logs cleared.",
      });
      loadCounts();
    } catch {
      setDbNotice({ type: "error", text: "Failed to clear decision logs." });
    } finally {
      setBusyAction(null);
    }
  };

  const handleResetDatabase = async () => {
    if (
      !window.confirm(
        "WARNING: Complete factory reset will erase all persons, embeddings, logs, and attendance. Are you completely sure?"
      )
    ) {
      return;
    }
    if (
      !window.confirm(
        "Final confirmation: This permanently wipes all FRS data. Click OK to proceed."
      )
    ) {
      return;
    }
    setBusyAction("reset");
    setDbNotice(null);
    try {
      const res = await api.resetDatabase();
      setDbNotice({
        type: "success",
        text: res.message || "Factory reset complete.",
      });
      loadCounts();
    } catch (err: any) {
      const detail = err.response?.data?.detail;
      setDbNotice({
        type: "error",
        text: detail ? `Reset failed: ${detail}` : "Failed to reset database.",
      });
    } finally {
      setBusyAction(null);
    }
  };

  const embeddingCount =
    audit?.people.reduce((sum, person) => sum + person.vector_count, 0) ?? 0;

  return (
    <div className="page">
      <div className="page-head">
        <div>
          <div className="page-kicker">
            <span className="page-index">05</span>
            <span className="kicker-rule" />
            <span>Configuration</span>
          </div>
          <h1>System</h1>
          <p>Operating mode, recognition thresholds and local data.</p>
        </div>
        <div className="page-actions">
          <button className="btn btn-ghost btn-sm" onClick={handleResetDefaults}>
            <RotateCcw className="icon" />
            Reset defaults
          </button>
          <button
            className="btn btn-primary"
            onClick={handleSaveThresholds}
            disabled={thresholdSaving}
          >
            {thresholdSaving ? (
              <span className="spinner spinner-sm" />
            ) : (
              <Save className="icon" />
            )}
            {thresholdSaving ? "Saving…" : "Save changes"}
          </button>
        </div>
      </div>

      <div className="settings-layout">
        <nav className="settings-nav" aria-label="Settings sections">
          {SECTIONS.map((section) => (
            <a
              key={section.id}
              href={`#${section.id}`}
              className={activeSection === section.id ? "is-active" : ""}
              onClick={(event) => goToSection(event, section.id)}
            >
              <span>{section.num}</span>
              {section.label}
            </a>
          ))}
        </nav>

        <div className="settings-content">
          <section className="settings-section" id="sys-mode">
            <div className="section-head">
              <span className="num">01</span>
              <div>
                <h2>Operating mode</h2>
                <p>
                  Choose how recognition is applied. The mode is global and applies
                  immediately.
                </p>
              </div>
            </div>

            <div className="mode-cards">
              <button
                className={`mode-card${mode === "attendance" ? " is-active" : ""}`}
                onClick={() => handleModeChange("attendance")}
                disabled={modeSaving}
                aria-pressed={mode === "attendance"}
              >
                <span className="radio" />
                {mode === "attendance" && <span className="chip chip-accent">Active</span>}
                <h3>Attendance</h3>
                <p>
                  Marks presence for every verified member. A failed match is logged
                  but does not affect the relay.
                </p>
              </button>
              <button
                className={`mode-card${mode === "entry" ? " is-active" : ""}`}
                onClick={() => handleModeChange("entry")}
                disabled={modeSaving}
                aria-pressed={mode === "entry"}
              >
                <span className="radio" />
                {mode === "entry" && <span className="chip chip-accent">Active</span>}
                <h3>Entry</h3>
                <p>
                  Requires a strict match and liveness pass before releasing the
                  turnstile. Failed or uncertain matches deny entry.
                </p>
              </button>
            </div>

            {modeNotice && <Notice notice={modeNotice} />}
          </section>

          <section className="settings-section" id="sys-recognition">
            <div className="section-head">
              <span className="num">02</span>
              <div>
                <h2>Recognition thresholds</h2>
                <p>
                  Stored in config.yaml and applied to the next decision. Save changes
                  from the page header.
                </p>
              </div>
            </div>

            {thresholdNotice && (
              <Notice
                notice={thresholdNotice}
                onClose={() => setThresholdNotice(null)}
              />
            )}

            <div className="settings-table">
              <div className="setting-row">
                <div className="setting-copy">
                  <strong>Attendance threshold</strong>
                  <p>Minimum cosine similarity to mark attendance.</p>
                </div>
                <input
                  type="range"
                  min="0.20"
                  max="0.85"
                  step="0.01"
                  value={tauAttendance}
                  onChange={(event) => setTauAttendance(parseFloat(event.target.value))}
                  style={fillStyle(tauAttendance, 0.2, 0.85)}
                  aria-label="Attendance threshold"
                />
                <input
                  className="setting-value"
                  value={tauAttendance.toFixed(3)}
                  readOnly
                  aria-label="Attendance threshold value"
                />
              </div>

              <div className="setting-row">
                <div className="setting-copy">
                  <strong>Entry threshold</strong>
                  <p>Minimum cosine similarity to release the turnstile.</p>
                </div>
                <input
                  type="range"
                  min="0.30"
                  max="0.90"
                  step="0.01"
                  value={tauEntry}
                  onChange={(event) => setTauEntry(parseFloat(event.target.value))}
                  style={fillStyle(tauEntry, 0.3, 0.9)}
                  aria-label="Entry threshold"
                />
                <input
                  className="setting-value"
                  value={tauEntry.toFixed(3)}
                  readOnly
                  aria-label="Entry threshold value"
                />
              </div>

              <div className="setting-row">
                <div className="setting-copy">
                  <strong>Margin delta</strong>
                  <p>Required gap between the best and second-best match.</p>
                </div>
                <input
                  type="range"
                  min="0.01"
                  max="0.25"
                  step="0.01"
                  value={marginDelta}
                  onChange={(event) => setMarginDelta(parseFloat(event.target.value))}
                  style={fillStyle(marginDelta, 0.01, 0.25)}
                  aria-label="Margin delta"
                />
                <input
                  className="setting-value"
                  value={marginDelta.toFixed(3)}
                  readOnly
                  aria-label="Margin delta value"
                />
              </div>

              <div className="setting-row">
                <div className="setting-copy">
                  <strong>Passive liveness</strong>
                  <p>Minimum liveness score accepted without an active challenge.</p>
                </div>
                <input
                  type="range"
                  min="0.10"
                  max="0.90"
                  step="0.05"
                  value={passiveThreshold}
                  onChange={(event) =>
                    setPassiveThreshold(parseFloat(event.target.value))
                  }
                  style={fillStyle(passiveThreshold, 0.1, 0.9)}
                  aria-label="Passive liveness threshold"
                />
                <input
                  className="setting-value"
                  value={passiveThreshold.toFixed(2)}
                  readOnly
                  aria-label="Passive liveness value"
                />
              </div>
            </div>
          </section>

          <section className="settings-section" id="sys-camera">
            <div className="section-head">
              <span className="num">03</span>
              <div>
                <h2>Cameras</h2>
                <p>
                  The backend owns every camera. The browser only receives the
                  streams.
                </p>
              </div>
            </div>

            {cameraNotice && (
              <Notice notice={cameraNotice} onClose={() => setCameraNotice(null)} />
            )}

            <div className="settings-rows">
              {cameras.length === 0 ? (
                <div className="settings-row">
                  <div className="settings-row-copy">
                    <strong>No cameras reported</strong>
                    <p>
                      Add camera sources to config.yaml and restart the backend.
                    </p>
                  </div>
                  <span className="chip chip-neutral">Offline</span>
                </div>
              ) : (
                cameras.map((camera) => (
                  <div className="settings-row" key={camera.id}>
                    <div className="settings-row-copy">
                      <strong>
                        {camera.label}
                        {camera.entry && (
                          <span
                            className="chip chip-accent"
                            style={{ marginLeft: 6 }}
                          >
                            Entry
                          </span>
                        )}
                      </strong>
                      <p>
                        {camera.id} · source {String(camera.index)}
                        {camera.active
                          ? ` · ${Math.round(camera.fps)} fps · ${camera.faces} face${
                              camera.faces === 1 ? "" : "s"
                            }`
                          : " · standby"}
                        {camera.last_error ? ` · ${camera.last_error}` : ""}
                      </p>
                    </div>
                    <span
                      className={`chip ${
                        camera.active ? "chip-success" : "chip-neutral"
                      }`}
                    >
                      {camera.active ? "Live" : "Standby"}
                    </span>
                    <button
                      className="btn btn-secondary btn-sm"
                      onClick={() =>
                        handleToggleCamera(camera.id, !camera.active)
                      }
                      disabled={busyCamera === camera.id}
                    >
                      {busyCamera === camera.id ? (
                        <span className="spinner spinner-sm" />
                      ) : (
                        <Power className="icon" />
                      )}
                      {camera.active ? "Standby" : "Turn on"}
                    </button>
                  </div>
                ))
              )}
            </div>

            <div className="settings-rows" style={{ marginTop: 14 }}>
              <div className="settings-row">
                <div className="settings-row-copy">
                  <strong>Ownership</strong>
                  <p>
                    The backend process owns the cameras; the browser never opens
                    a device directly.
                  </p>
                </div>
                <span className="value">Backend</span>
              </div>

              <div className="settings-row">
                <div className="settings-row-copy">
                  <strong>Entry camera</strong>
                  <p>
                    Only the camera flagged Entry may release the simulated
                    turnstile. Other cameras record attendance and events only.
                  </p>
                </div>
                <span className="value">
                  {cameras.find((camera) => camera.entry)?.label || "—"}
                </span>
              </div>

              <div className="settings-row">
                <div className="settings-row-copy">
                  <strong>Transport</strong>
                  <p>Local MJPEG streams. Video never leaves this machine.</p>
                </div>
                <span className="value">MJPEG / localhost</span>
              </div>
            </div>
          </section>

          <section className="settings-section" id="sys-data">
            <div className="section-head">
              <span className="num">04</span>
              <div>
                <h2>Data</h2>
                <p>
                  Everything is stored locally in SQLite. No cloud services are used.
                </p>
              </div>
            </div>

            {dbNotice && (
              <Notice notice={dbNotice} onClose={() => setDbNotice(null)} />
            )}

            <div className="settings-rows">
              <div className="settings-row">
                <div className="settings-row-copy">
                  <strong>Database</strong>
                  <p>data/frs.db · SQLite</p>
                </div>
                <span className="value">Local file</span>
              </div>
              <div className="settings-row">
                <div className="settings-row-copy">
                  <strong>Identity profiles</strong>
                  <p>People and their face embeddings.</p>
                </div>
                <span className="value">
                  {audit
                    ? `${audit.total_identities} profiles · ${embeddingCount} embeddings`
                    : stats
                    ? `${stats.total_people} profiles`
                    : "—"}
                </span>
              </div>
              <div className="settings-row">
                <div className="settings-row-copy">
                  <strong>Decision log</strong>
                  <p>Recognition attempts recorded today.</p>
                </div>
                <span className="value">
                  {stats ? `${stats.today_events} events` : "—"}
                </span>
              </div>
              <div className="settings-row">
                <div className="settings-row-copy">
                  <strong>Attendance records</strong>
                  <p>Verified check-ins recorded today.</p>
                </div>
                <span className="value">
                  {stats ? `${stats.today_attendance} check-ins` : "—"}
                </span>
              </div>
            </div>

            <div className="danger-actions" style={{ marginTop: 14 }}>
              <button
                className="btn btn-secondary btn-sm"
                onClick={handleExportAttendance}
                disabled={exporting}
              >
                {exporting ? (
                  <span className="spinner spinner-sm" />
                ) : (
                  <Download className="icon" />
                )}
                {exporting ? "Exporting…" : "Export attendance CSV"}
              </button>
            </div>
          </section>

          <section className="settings-section" id="sys-security">
            <div className="section-head">
              <span className="num">05</span>
              <div>
                <h2>Security</h2>
                <p>
                  The API binds to localhost and requires administrator authentication.
                </p>
              </div>
            </div>

            <div className="settings-rows">
              <div className="settings-row">
                <div className="settings-row-copy">
                  <strong>Administrator password</strong>
                  <p>Salted scrypt hash stored locally. Reset from a terminal:</p>
                  <code className="settings-code">
                    python -m frs.cli set-password --password &lt;new&gt;
                  </code>
                </div>
                <span className="chip chip-neutral">CLI only</span>
              </div>
              <div className="settings-row">
                <div className="settings-row-copy">
                  <strong>Session token</strong>
                  <p>Issued at sign-in. Expired sessions must sign in again.</p>
                </div>
                <span className="value">1 hour TTL</span>
              </div>
              <div className="settings-row">
                <div className="settings-row-copy">
                  <strong>Failed-login lockout</strong>
                  <p>Five failed attempts lock the client for 60 seconds.</p>
                </div>
                <span className="value">5 attempts / 60 s</span>
              </div>
              <div className="settings-row">
                <div className="settings-row-copy">
                  <strong>API binding</strong>
                  <p>Local-only service with bearer-token authentication.</p>
                </div>
                <span className="value">127.0.0.1</span>
              </div>
            </div>

            <div className="danger-zone">
              <h3>Danger zone</h3>
              <p>
                These actions are irreversible. Export attendance data before clearing
                local records.
              </p>
              <div className="danger-actions">
                <button
                  className="btn btn-danger btn-sm"
                  onClick={handleClearEmbeddings}
                  disabled={busyAction !== null}
                >
                  <Trash2 className="icon" />
                  {busyAction === "embeddings" ? "Clearing…" : "Clear embeddings"}
                </button>
                <button
                  className="btn btn-danger btn-sm"
                  onClick={handleClearAttendance}
                  disabled={busyAction !== null}
                >
                  <History className="icon" />
                  {busyAction === "attendance" ? "Clearing…" : "Clear attendance"}
                </button>
                <button
                  className="btn btn-danger btn-sm"
                  onClick={handleClearEvents}
                  disabled={busyAction !== null}
                >
                  <Activity className="icon" />
                  {busyAction === "events" ? "Clearing…" : "Clear event log"}
                </button>
                <button
                  className="btn btn-danger btn-sm"
                  onClick={handleResetDatabase}
                  disabled={busyAction !== null}
                >
                  <Trash2 className="icon" />
                  {busyAction === "reset" ? "Wiping all…" : "Reset database"}
                </button>
              </div>
            </div>
          </section>
        </div>
      </div>
    </div>
  );
}
