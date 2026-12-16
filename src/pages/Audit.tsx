import { useEffect, useMemo, useState } from "react";
import { api, AuditEntry } from "../api/client";
import { FileClock, RefreshCw, Search, ShieldAlert } from "lucide-react";

const PAGE_SIZE = 50;

function auditTime(ts: string) {
  if (!ts) return "—";
  const date = new Date(ts);
  if (Number.isNaN(date.getTime())) return ts;
  return date.toLocaleString("en-GB", {
    dateStyle: "medium",
    timeStyle: "medium",
    hour12: false,
  });
}

/** Split "account.create:Manager:admin" into verb and detail. */
function splitAction(action: string) {
  const index = action.indexOf(":");
  if (index === -1) return { verb: action, detail: "" };
  return { verb: action.slice(0, index), detail: action.slice(index + 1) };
}

function actionChip(action: string) {
  if (action.startsWith("database.")) return "chip-danger";
  if (action.startsWith("account.")) return "chip-warning";
  return "chip-neutral";
}

export default function Audit() {
  const [entries, setEntries] = useState<AuditEntry[]>([]);
  const [actors, setActors] = useState<string[]>([]);
  const [total, setTotal] = useState(0);
  const [actor, setActor] = useState("");
  const [action, setAction] = useState("");
  const [draft, setDraft] = useState("");
  const [includeAccess, setIncludeAccess] = useState(false);
  const [loading, setLoading] = useState(true);
  const [loadingMore, setLoadingMore] = useState(false);
  const [error, setError] = useState("");
  const [reloadToken, setReloadToken] = useState(0);

  // Typing should not fire a request per keystroke.
  useEffect(() => {
    const timer = window.setTimeout(() => setAction(draft.trim()), 300);
    return () => window.clearTimeout(timer);
  }, [draft]);

  useEffect(() => {
    let cancelled = false;
    setLoading(true);
    setError("");
    api
      .listAudit({
        actor: actor || undefined,
        action: action || undefined,
        include_access: includeAccess,
        limit: PAGE_SIZE,
        offset: 0,
      })
      .then((res) => {
        if (cancelled) return;
        setEntries(res.entries || []);
        setActors(res.actors || []);
        setTotal(res.total || 0);
      })
      .catch(() => {
        if (!cancelled) setError("The audit trail could not be loaded.");
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, [actor, action, includeAccess, reloadToken]);

  const loadOlder = async () => {
    setLoadingMore(true);
    setError("");
    try {
      const res = await api.listAudit({
        actor: actor || undefined,
        action: action || undefined,
        include_access: includeAccess,
        limit: PAGE_SIZE,
        offset: entries.length,
      });
      setEntries((current) => [...current, ...(res.entries || [])]);
      setTotal(res.total || 0);
    } catch {
      setError("Could not load older entries.");
    } finally {
      setLoadingMore(false);
    }
  };

  const newest = useMemo(() => (entries.length > 0 ? auditTime(entries[0].ts) : "—"), [
    entries,
  ]);

  return (
    <div className="page">
      <div className="page-head">
        <div>
          <div className="page-kicker">
            <span className="page-index">07</span>
            <span className="kicker-rule" />
            <span>Forensics</span>
          </div>
          <h1>Audit</h1>
          <p>Account, configuration and data actions, with the account that made them.</p>
        </div>
        <div className="page-actions">
          <button
            className="btn btn-secondary"
            onClick={() => setReloadToken((token) => token + 1)}
            disabled={loading}
          >
            <RefreshCw className="icon" />
            Refresh
          </button>
        </div>
      </div>

      <div className="mini-stats">
        <div className="mini-stat">
          <span>Entries</span>
          <strong>{total}</strong>
          <small>matching the filters</small>
        </div>
        <div className="mini-stat">
          <span>Accounts</span>
          <strong>{actors.length}</strong>
          <small>appearing in the trail</small>
        </div>
        <div className="mini-stat">
          <span>Newest</span>
          <strong style={{ fontSize: "1rem" }}>{newest}</strong>
          <small>most recent entry</small>
        </div>
      </div>

      <div className="filterbar">
        <select
          className="select"
          aria-label="Filter by account"
          value={actor}
          onChange={(event) => setActor(event.target.value)}
        >
          <option value="">All accounts</option>
          {actors.map((name) => (
            <option key={name} value={name}>
              {name}
            </option>
          ))}
        </select>
        <div className="search search-sm">
          <Search className="icon" />
          <input
            type="search"
            placeholder="Filter by action prefix…"
            aria-label="Filter by action prefix"
            value={draft}
            onChange={(event) => setDraft(event.target.value)}
          />
        </div>
        <button
          className={`chip-filter${includeAccess ? " is-active" : ""}`}
          onClick={() => setIncludeAccess((current) => !current)}
          aria-pressed={includeAccess}
        >
          Door access
        </button>
      </div>

      <div className="panel">
        <div className="panel-head">
          <h3>Audit trail</h3>
          <span className="label" style={{ letterSpacing: ".04em" }}>
            Showing {entries.length} of {total} entries
          </span>
        </div>

        {loading ? (
          <div className="loading-state">
            <span className="spinner" />
            Loading audit trail…
          </div>
        ) : error && entries.length === 0 ? (
          <div className="empty-state">
            <div className="empty-icon">
              <ShieldAlert className="icon" />
            </div>
            <h3>{error}</h3>
            <p>Sign in again, or reload the page to retry.</p>
          </div>
        ) : entries.length === 0 ? (
          <div className="empty-state">
            <div className="empty-icon">
              <FileClock className="icon" />
            </div>
            <h3>No audit entries</h3>
            <p>
              Account changes, threshold updates, person edits and destructive data
              operations are recorded here as they happen.
            </p>
          </div>
        ) : (
          <>
            <div className="table-wrap">
              <table className="data log-table">
                <thead>
                  <tr>
                    <th>Time</th>
                    <th>Account</th>
                    <th>Action</th>
                    <th>Detail</th>
                  </tr>
                </thead>
                <tbody>
                  {entries.map((entry) => {
                    const { verb, detail } = splitAction(entry.action);
                    return (
                      <tr key={entry.id}>
                        <td className="mono" title={entry.ts}>
                          {auditTime(entry.ts)}
                        </td>
                        <td>{entry.actor}</td>
                        <td>
                          <span className={`chip ${actionChip(entry.action)}`}>
                            <span className="mono">{verb}</span>
                          </span>
                        </td>
                        <td className="mono">{detail || "—"}</td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
            <div
              style={{
                display: "flex",
                alignItems: "center",
                justifyContent: "space-between",
                gap: "1rem",
                padding: ".75rem 1rem",
              }}
            >
              <small
                className="label"
                style={{ letterSpacing: ".04em" }}
                role={error ? "alert" : undefined}
              >
                {error ||
                  "Accounts are shared labels, not people. Door grants stay hidden unless “Door access” is on."}
              </small>
              {entries.length < total && (
                <button className="btn btn-secondary" onClick={loadOlder} disabled={loadingMore}>
                  {loadingMore ? "Loading…" : `Load ${Math.min(PAGE_SIZE, total - entries.length)} older`}
                </button>
              )}
            </div>
          </>
        )}
      </div>
    </div>
  );
}
