import { Fragment, useEffect, useMemo, useState } from "react";
import { api, CameraStatus, PersonItem } from "../api/client";
import {
  Activity,
  AlertTriangle,
  Check,
  ChevronDown,
  RefreshCw,
  Search,
  X,
} from "lucide-react";

interface EventItem {
  id: number;
  ts: string;
  mode: string;
  person_id?: string;
  decision: string;
  score?: number;
  margin?: number;
  liveness?: number;
  camera_id?: string;
  camera_label?: string;
}

interface ThresholdConfig {
  tau_attendance: number;
  tau_entry: number;
  margin_delta: number;
  passive_threshold: number;
}

const DEFAULT_THRESHOLDS: ThresholdConfig = {
  tau_attendance: 0.55,
  tau_entry: 0.65,
  margin_delta: 0.1,
  passive_threshold: 0.5,
};

function eventTime(ts: string) {
  if (!ts) return "—";
  const date = new Date(ts);
  if (Number.isNaN(date.getTime())) return ts;
  return date.toLocaleTimeString("en-GB", { hour12: false });
}

function initials(name: string) {
  const parts = name.trim().split(/\s+/).filter(Boolean);
  if (parts.length === 0) return "?";
  return parts
    .slice(0, 2)
    .map((part) => part.charAt(0).toUpperCase())
    .join("");
}

function decisionLabel(decision: string) {
  if (!decision) return "Unknown";
  return decision.charAt(0).toUpperCase() + decision.slice(1);
}

export default function Events() {
  const [events, setEvents] = useState<EventItem[]>([]);
  const [people, setPeople] = useState<PersonItem[]>([]);
  const [config, setConfig] = useState<ThresholdConfig>(DEFAULT_THRESHOLDS);
  const [mode, setMode] = useState("");
  const [decision, setDecision] = useState("");
  const [cameraId, setCameraId] = useState("");
  const [cameras, setCameras] = useState<CameraStatus[]>([]);
  const [search, setSearch] = useState("");
  const [loading, setLoading] = useState(true);
  const [expanded, setExpanded] = useState<number | null>(null);

  const load = async () => {
    setLoading(true);
    try {
      const res = await api.getEvents({
        mode: mode || undefined,
        decision: decision || undefined,
        camera_id: cameraId || undefined,
      });
      setEvents(res.events || []);
    } catch {
      /* ignore */
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    load();
  }, [mode, decision, cameraId]);

  useEffect(() => {
    api
      .listPeople()
      .then((res) => setPeople(res.people || []))
      .catch(() => {});
    api
      .getCameras()
      .then((res) => setCameras(res.cameras || []))
      .catch(() => {});
    api
      .getConfig()
      .then((res) => {
        setConfig({
          tau_attendance: res.tau_attendance ?? DEFAULT_THRESHOLDS.tau_attendance,
          tau_entry: res.tau_entry ?? DEFAULT_THRESHOLDS.tau_entry,
          margin_delta: res.margin_delta ?? DEFAULT_THRESHOLDS.margin_delta,
          passive_threshold: res.passive_threshold ?? DEFAULT_THRESHOLDS.passive_threshold,
        });
      })
      .catch(() => {});
  }, []);

  const peopleById = useMemo(() => {
    const map = new Map<string, PersonItem>();
    people.forEach((person) => map.set(person.id, person));
    return map;
  }, [people]);

  const filtered = useMemo(() => {
    const query = search.trim().toLowerCase();
    if (!query) return events;
    return events.filter((event) => {
      const person = event.person_id ? peopleById.get(event.person_id) : undefined;
      return (
        String(event.id).includes(query) ||
        event.person_id?.toLowerCase().includes(query) ||
        person?.name.toLowerCase().includes(query) ||
        event.camera_label?.toLowerCase().includes(query) ||
        event.camera_id?.toLowerCase().includes(query) ||
        event.decision.toLowerCase().includes(query)
      );
    });
  }, [events, search, peopleById]);

  const summary = useMemo(() => {
    const allowed = events.filter((event) => event.decision === "allow").length;
    const denied = events.filter((event) => event.decision === "deny").length;
    const gating = events.filter((event) => event.decision === "gating").length;
    const scores = events
      .map((event) => event.score)
      .filter((score): score is number => typeof score === "number")
      .sort((a, b) => a - b);
    const median =
      scores.length === 0
        ? null
        : scores.length % 2 === 1
        ? scores[Math.floor(scores.length / 2)]
        : (scores[scores.length / 2 - 1] + scores[scores.length / 2]) / 2;
    return { allowed, denied, gating, median };
  }, [events]);

  const noteFor = (event: EventItem) => {
    const threshold =
      event.mode === "entry" ? config.tau_entry : config.tau_attendance;
    if (event.decision === "allow") {
      return `Score ${
        event.score !== undefined ? event.score.toFixed(3) : "—"
      } is at or above the ${event.mode} threshold (${threshold.toFixed(
        2
      )}). ${
        event.margin !== undefined && event.margin >= config.margin_delta
          ? "Match margin is above the required gap. "
          : ""
      }${
        event.liveness !== undefined && event.liveness >= config.passive_threshold
          ? "Liveness passed. "
          : ""
      }The decision was recorded in the audit log.`;
    }
    if (event.decision === "gating") {
      return `Score ${
        event.score !== undefined ? event.score.toFixed(3) : "—"
      } is near the ${event.mode} threshold (${threshold.toFixed(
        2
      )}), but the match margin or liveness evidence was not sufficient to release the relay.`;
    }
    if (event.decision === "deny") {
      const reasons: string[] = [];
      if (event.score !== undefined && event.score < threshold) {
        reasons.push(`score below the ${threshold.toFixed(2)} ${event.mode} threshold`);
      }
      if (event.margin !== undefined && event.margin < config.margin_delta) {
        reasons.push(`margin below ${config.margin_delta.toFixed(2)}`);
      }
      if (
        event.liveness !== undefined &&
        event.liveness < config.passive_threshold
      ) {
        reasons.push(`liveness below ${config.passive_threshold.toFixed(2)}`);
      }
      return reasons.length > 0
        ? `Entry denied because ${reasons.join(", ")}. No attendance record was created.`
        : "Entry denied by policy. No attendance record was created.";
    }
    return "The pipeline returned no confident identity match for this attempt.";
  };

  return (
    <div className="page">
      <div className="page-head">
        <div>
          <div className="page-kicker">
            <span className="page-index">02</span>
            <span className="kicker-rule" />
            <span>Operations</span>
          </div>
          <h1>Activity</h1>
          <p>Every decision, score and relay event in one audit trail.</p>
        </div>
        <div className="page-actions">
          <button className="btn btn-secondary" onClick={load} disabled={loading}>
            <RefreshCw className="icon" />
            Refresh
          </button>
        </div>
      </div>

      <div className="mini-stats">
        <div className="mini-stat">
          <span>Allowed</span>
          <strong>{summary.allowed}</strong>
          <small className="text-success">in current view</small>
        </div>
        <div className="mini-stat">
          <span>Denied</span>
          <strong>{summary.denied}</strong>
          <small>in current view</small>
        </div>
        <div className="mini-stat">
          <span>Gating</span>
          <strong>{summary.gating}</strong>
          <small>withheld decisions</small>
        </div>
        <div className="mini-stat">
          <span>Median score</span>
          <strong>{summary.median !== null ? summary.median.toFixed(3) : "—"}</strong>
          <small>current result set</small>
        </div>
      </div>

      <div className="filterbar">
        <div className="filter-chips">
          {[
            { value: "", label: "All" },
            { value: "allow", label: "Allow" },
            { value: "deny", label: "Deny" },
            { value: "gating", label: "Gating" },
          ].map((item) => (
            <button
              key={item.value || "all"}
              className={`chip-filter${decision === item.value ? " is-active" : ""}`}
              onClick={() => setDecision(item.value)}
            >
              {item.label}
            </button>
          ))}
        </div>
        <div className="search search-sm">
          <Search className="icon" />
          <input
            type="search"
            placeholder="Search person or ID…"
            aria-label="Search events"
            value={search}
            onChange={(event) => setSearch(event.target.value)}
          />
        </div>
        <select
          className="select"
          aria-label="Filter by mode"
          value={mode}
          onChange={(event) => setMode(event.target.value)}
        >
          <option value="">All modes</option>
          <option value="attendance">Attendance</option>
          <option value="entry">Entry</option>
        </select>
        <select
          className="select"
          aria-label="Filter by camera"
          value={cameraId}
          onChange={(event) => setCameraId(event.target.value)}
        >
          <option value="">All cameras</option>
          {cameras.map((camera) => (
            <option key={camera.id} value={camera.id}>
              {camera.label}
            </option>
          ))}
        </select>
      </div>

      <div className="panel">
        <div className="panel-head">
          <h3>Decision log</h3>
          <span className="label" style={{ letterSpacing: ".04em" }}>
            Showing {filtered.length} of {events.length} events
          </span>
        </div>

        {loading ? (
          <div className="loading-state">
            <span className="spinner" />
            Loading event audit log…
          </div>
        ) : filtered.length === 0 ? (
          <div className="empty-state">
            <div className="empty-icon">
              <Activity className="icon" />
            </div>
            <h3>No events recorded</h3>
            <p>
              Events generated by the recognition pipeline will appear here. Adjust
              the filters or refresh the log.
            </p>
          </div>
        ) : (
          <div className="table-wrap">
            <table className="data log-table">
              <thead>
                <tr>
                  <th>Time</th>
                  <th>Person</th>
                  <th>Camera</th>
                  <th>Mode</th>
                  <th>Decision</th>
                  <th>Score</th>
                  <th>Margin</th>
                  <th>Liveness</th>
                  <th className="th-action">
                    <span className="sr-only">Detail</span>
                  </th>
                </tr>
              </thead>
              <tbody>
                {filtered.map((event) => {
                  const person = event.person_id
                    ? peopleById.get(event.person_id)
                    : undefined;
                  const name = person?.name || event.person_id || "Unidentified face";
                  const isOpen = expanded === event.id;
                  const d = event.decision?.toLowerCase();
                  const chipClass =
                    d === "allow"
                      ? "chip-success"
                      : d === "deny"
                      ? "chip-danger"
                      : d === "gating"
                      ? "chip-warning"
                      : "chip-neutral";
                  return (
                    <Fragment key={event.id}>
                      <tr
                        className={`log-row${isOpen ? " is-open" : ""}`}
                        onClick={() => setExpanded(isOpen ? null : event.id)}
                      >
                        <td className="mono" title={event.ts}>
                          {eventTime(event.ts)}
                        </td>
                        <td>
                          <div className="person-cell">
                            <span className="person-avatar">
                              {event.person_id ? initials(name) : "?"}
                            </span>
                            <div>
                              <div className="person-name">{name}</div>
                              <div className="person-id">
                                {event.person_id || "no match"}
                              </div>
                            </div>
                          </div>
                        </td>
                        <td>{event.camera_label || event.camera_id || "—"}</td>
                        <td>{decisionLabel(event.mode)}</td>
                        <td>
                          <span className={`chip ${chipClass}`}>
                            {d === "allow" ? (
                              <Check className="icon" />
                            ) : d === "deny" ? (
                              <X className="icon" />
                            ) : d === "gating" ? (
                              <AlertTriangle className="icon" />
                            ) : null}
                            {decisionLabel(event.decision)}
                          </span>
                        </td>
                        <td className="mono">
                          {event.score !== null && event.score !== undefined
                            ? event.score.toFixed(3)
                            : "—"}
                        </td>
                        <td className="mono">
                          {event.margin !== null && event.margin !== undefined
                            ? event.margin.toFixed(3)
                            : "—"}
                        </td>
                        <td className="mono">
                          {event.liveness !== null && event.liveness !== undefined
                            ? event.liveness.toFixed(3)
                            : "—"}
                        </td>
                        <td className="td-action">
                          <ChevronDown className="icon icon-chevron" />
                        </td>
                      </tr>
                      {isOpen && (
                        <tr className="detail-row is-open">
                          <td colSpan={9}>
                            <div className="detail-grid">
                              <div>
                                <span>Match score</span>
                                <strong>
                                  {event.score !== undefined && event.score !== null
                                    ? event.score.toFixed(3)
                                    : "—"}
                                </strong>
                                {event.score !== undefined && event.score !== null && (
                                  <div className="meter-sm">
                                    <i
                                      style={{
                                        width: `${Math.max(
                                          0,
                                          Math.min(100, event.score * 100)
                                        )}%`,
                                      }}
                                    />
                                  </div>
                                )}
                              </div>
                              <div>
                                <span>Margin delta</span>
                                <strong>
                                  {event.margin !== undefined && event.margin !== null
                                    ? event.margin.toFixed(3)
                                    : "—"}
                                </strong>
                                {event.margin !== undefined && event.margin !== null && (
                                  <div className="meter-sm">
                                    <i
                                      style={{
                                        width: `${Math.max(
                                          0,
                                          Math.min(100, event.margin * 100)
                                        )}%`,
                                      }}
                                    />
                                  </div>
                                )}
                              </div>
                              <div>
                                <span>Liveness</span>
                                <strong>
                                  {event.liveness !== undefined &&
                                  event.liveness !== null
                                    ? event.liveness.toFixed(3)
                                    : "—"}
                                </strong>
                                {event.liveness !== undefined &&
                                  event.liveness !== null && (
                                    <div
                                      className={`meter-sm${
                                        event.liveness >= config.passive_threshold
                                          ? " success"
                                          : ""
                                      }`}
                                    >
                                      <i
                                        style={{
                                          width: `${Math.max(
                                            0,
                                            Math.min(100, event.liveness * 100)
                                          )}%`,
                                        }}
                                      />
                                    </div>
                                  )}
                              </div>
                              <div className="detail-note">
                                <span>Why this decision</span>
                                <p>{noteFor(event)}</p>
                              </div>
                            </div>
                          </td>
                        </tr>
                      )}
                    </Fragment>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}

        <div className="table-foot">
          <span>
            {filtered.length} of {events.length} events · newest first
          </span>
          <span className="mono">Click a row to inspect the decision</span>
        </div>
      </div>
    </div>
  );
}
