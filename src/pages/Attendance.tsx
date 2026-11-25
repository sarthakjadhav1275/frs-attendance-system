import { useEffect, useMemo, useState } from "react";
import { api } from "../api/client";
import {
  Calendar,
  CalendarCheck2,
  Clock,
  Download,
  Search,
  X,
} from "lucide-react";

interface AttendanceRecord {
  id?: string;
  person_id: string;
  name?: string;
  date: string;
  first_in?: string;
  last_seen?: string;
  source?: string;
  source_label?: string;
}

interface DayPoint {
  date: string;
  label: string;
  count: number;
  isToday: boolean;
}

const ON_TIME_HOUR = 10;

function parseTime(raw?: string): { hour: number; minute: number; display: string } | null {
  if (!raw) return null;
  let part = raw;
  if (part.includes("T")) {
    part = part.split("T")[1];
  } else if (part.includes(" ")) {
    part = part.split(" ")[1];
  }
  const match = part.match(/^(\d{1,2}):(\d{2})/);
  if (!match) return null;
  const hour = parseInt(match[1], 10);
  const minute = parseInt(match[2], 10);
  return {
    hour,
    minute,
    display: `${String(hour).padStart(2, "0")}:${String(minute).padStart(2, "0")}`,
  };
}

function formatDate(raw?: string) {
  if (!raw) return "—";
  const date = new Date(`${raw}T00:00:00`);
  if (Number.isNaN(date.getTime())) return raw;
  return date.toLocaleDateString("en-GB", {
    day: "2-digit",
    month: "short",
    year: "numeric",
  });
}

function initials(name: string) {
  const parts = name.trim().split(/\s+/).filter(Boolean);
  if (parts.length === 0) return "?";
  return parts
    .slice(0, 2)
    .map((part) => part.charAt(0).toUpperCase())
    .join("");
}

export default function Attendance() {
  const [records, setRecords] = useState<AttendanceRecord[]>([]);
  const [trendRecords, setTrendRecords] = useState<AttendanceRecord[]>([]);
  const [totalPeople, setTotalPeople] = useState(0);
  const [date, setDate] = useState("");
  const [searchTerm, setSearchTerm] = useState("");
  const [filterType, setFilterType] = useState<"all" | "today" | "ontime" | "late">(
    "all"
  );
  const [loading, setLoading] = useState(true);
  const [exporting, setExporting] = useState(false);
  const [exportError, setExportError] = useState<string | null>(null);

  const todayStr = useMemo(() => {
    const now = new Date();
    const y = now.getFullYear();
    const m = String(now.getMonth() + 1).padStart(2, "0");
    const d = String(now.getDate()).padStart(2, "0");
    return `${y}-${m}-${d}`;
  }, []);

  const load = async () => {
    setLoading(true);
    try {
      const res = await api.getAttendance(date || undefined);
      setRecords(res.attendance || []);
    } catch {
      /* ignore */
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    load();
  }, [date]);

  useEffect(() => {
    api
      .getAttendance()
      .then((res) => setTrendRecords(res.attendance || []))
      .catch(() => {});
    api
      .listPeople()
      .then((res) => setTotalPeople((res.people || []).length))
      .catch(() => {});
  }, []);

  const handleExport = async () => {
    setExporting(true);
    setExportError(null);
    try {
      const blob = await api.exportAttendanceCsv(date || undefined);
      const url = URL.createObjectURL(blob);
      const anchor = document.createElement("a");
      anchor.href = url;
      anchor.download = `attendance_${date || "all"}.csv`;
      anchor.click();
      URL.revokeObjectURL(url);
    } catch {
      setExportError("Failed to export attendance CSV.");
    } finally {
      setExporting(false);
    }
  };

  const filtered = useMemo(() => {
    return records.filter((record) => {
      if (searchTerm.trim()) {
        const term = searchTerm.toLowerCase();
        const matchesName = record.name?.toLowerCase().includes(term);
        const matchesId = record.person_id.toLowerCase().includes(term);
        if (!matchesName && !matchesId) return false;
      }
      if (filterType === "today") return record.date === todayStr;
      if (filterType === "ontime") {
        const parsed = parseTime(record.first_in);
        return parsed ? parsed.hour < ON_TIME_HOUR : true;
      }
      if (filterType === "late") {
        const parsed = parseTime(record.first_in);
        return parsed ? parsed.hour >= ON_TIME_HOUR : false;
      }
      return true;
    });
  }, [records, searchTerm, filterType, todayStr]);

  const metrics = useMemo(() => {
    const hourCounts: Record<number, number> = {};
    for (let hour = 6; hour <= 20; hour += 1) hourCounts[hour] = 0;

    let onTimeCount = 0;
    let lateCount = 0;

    records.forEach((record) => {
      const parsed = parseTime(record.first_in);
      if (!parsed) return;
      if (parsed.hour < ON_TIME_HOUR) onTimeCount += 1;
      else lateCount += 1;
      if (hourCounts[parsed.hour] !== undefined) hourCounts[parsed.hour] += 1;
    });

    const uniquePresent = new Set(records.map((record) => record.person_id)).size;
    const validTimeCount = onTimeCount + lateCount;
    const rate = totalPeople > 0 ? Math.round((uniquePresent / totalPeople) * 100) : 0;

    let peakHour = 9;
    let peakCount = 0;
    Object.entries(hourCounts).forEach(([hour, count]) => {
      if (count > peakCount) {
        peakCount = count;
        peakHour = parseInt(hour, 10);
      }
    });

    const trendSource = trendRecords.length > 0 ? trendRecords : records;
    const last7Days: DayPoint[] = [];
    for (let offset = 6; offset >= 0; offset -= 1) {
      const day = new Date();
      day.setDate(day.getDate() - offset);
      const iso = `${day.getFullYear()}-${String(day.getMonth() + 1).padStart(
        2,
        "0"
      )}-${String(day.getDate()).padStart(2, "0")}`;
      const count = trendSource.filter((record) => record.date === iso).length;
      last7Days.push({
        date: iso,
        label: day.toLocaleDateString("en-US", { weekday: "short" }),
        count,
        isToday: iso === todayStr,
      });
    }

    return {
      present: uniquePresent,
      onTimeCount,
      lateCount,
      rate,
      validTimeCount,
      hourCounts,
      peakHour,
      peakCount,
      last7Days,
      totalCount: records.length,
    };
  }, [records, trendRecords, totalPeople, todayStr]);

  const maxHour = Math.max(1, ...Object.values(metrics.hourCounts));
  const maxDayCount = Math.max(1, ...metrics.last7Days.map((day) => day.count));

  const trendPoints = metrics.last7Days.map((day, index) => {
    const x = 10 + index * 50;
    const y = 130 - (day.count / maxDayCount) * 110;
    return { ...day, x, y };
  });
  const trendLine = trendPoints
    .map((point, index) => `${index === 0 ? "M" : "L"}${point.x},${point.y}`)
    .join(" ");
  const trendArea = `${trendLine} L310,130 L10,130 Z`;
  const peakDisplay =
    metrics.peakCount > 0
      ? `${String(metrics.peakHour).padStart(2, "0")}:00`
      : "—";

  return (
    <div className="page">
      <div className="page-head">
        <div>
          <div className="page-kicker">
            <span className="page-index">04</span>
            <span className="kicker-rule" />
            <span>Records</span>
          </div>
          <h1>Attendance</h1>
          <p>Daily presence, punctuality and exportable records.</p>
        </div>
        <div className="page-actions">
          <div className="date-field">
            <Calendar className="icon" />
            <input
              type="date"
              value={date}
              onChange={(event) => setDate(event.target.value)}
              aria-label="Attendance date"
            />
          </div>
          {date && (
            <button className="btn btn-ghost btn-sm" onClick={() => setDate("")}>
              <X className="icon" />
              Clear
            </button>
          )}
          <button
            className="btn btn-secondary"
            onClick={handleExport}
            disabled={exporting || filtered.length === 0}
          >
            {exporting ? <span className="spinner spinner-sm" /> : <Download className="icon" />}
            Export CSV
          </button>
        </div>
      </div>

      <div className="metric-band">
        <div className="metric">
          <span>Present</span>
          <strong className="mono">{metrics.present}</strong>
          <small>of {totalPeople || "—"} enrolled profiles</small>
        </div>
        <div className="metric">
          <span>On time</span>
          <strong className="mono">{metrics.onTimeCount}</strong>
          <small>first entry before 10:00</small>
        </div>
        <div className="metric">
          <span>Late</span>
          <strong className="mono">{metrics.lateCount}</strong>
          <small>first entry after 10:00</small>
        </div>
        <div className="metric">
          <span>Attendance rate</span>
          <strong className="mono">
            {metrics.rate}
            <em>%</em>
          </strong>
          <small>current view</small>
        </div>
      </div>

      <div className="charts">
        <section className="panel chart">
          <div className="chart-head">
            <div>
              <h3>Check-in distribution</h3>
              <p>
                First entry per person, by hour
                {metrics.peakCount > 0 ? ` · peak ${peakDisplay}` : ""}
              </p>
            </div>
            <span className="chip chip-accent">06–20</span>
          </div>
          <div className="chart-plot">
            <div className="grid-lines" aria-hidden="true">
              <i style={{ bottom: 0 }} />
              <span style={{ bottom: 0 }}>0</span>
              {maxHour > 1 && (
                <>
                  <i style={{ bottom: "50%" }} />
                  <span style={{ bottom: "50%" }}>{Math.ceil(maxHour / 2)}</span>
                </>
              )}
              <i style={{ bottom: "100%" }} />
              <span style={{ bottom: "100%" }}>{maxHour}</span>
            </div>
            <div className="bars">
              {Object.entries(metrics.hourCounts).map(([hour, count]) => {
                const height = count === 0 ? "2px" : `${Math.max(6, (count / maxHour) * 100)}%`;
                return (
                  <div
                    key={hour}
                    className={`bar${count === maxHour && count > 0 ? " is-peak" : ""}`}
                    style={{ height }}
                    data-value={count}
                    title={`${hour}:00 · ${count} check-in${count === 1 ? "" : "s"}`}
                  >
                    <span>{String(hour).padStart(2, "0")}</span>
                  </div>
                );
              })}
            </div>
          </div>
        </section>

        <section className="panel chart">
          <div className="chart-head">
            <div>
              <h3>7-day trend</h3>
              <p>Check-ins per day, all profiles</p>
            </div>
            <span className="chip chip-accent">Peak {maxDayCount}</span>
          </div>
          <div className="trend-wrap">
            <svg
              viewBox="0 0 320 140"
              role="img"
              aria-label="Attendance check-ins over the last seven days"
            >
              <defs>
                <linearGradient id="trendFill" x1="0" y1="0" x2="0" y2="1">
                  <stop offset="0%" stopColor="#1F4BD8" stopOpacity="0.18" />
                  <stop offset="100%" stopColor="#1F4BD8" stopOpacity="0" />
                </linearGradient>
              </defs>
              {[20, 50, 80, 110].map((y) => (
                <line
                  key={y}
                  x1="10"
                  y1={y}
                  x2="310"
                  y2={y}
                  stroke="#DCE0DD"
                  strokeDasharray="2 4"
                />
              ))}
              <line x1="10" y1="130" x2="310" y2="130" stroke="#DCE0DD" />
              <path d={trendArea} fill="url(#trendFill)" />
              <path
                d={trendLine}
                fill="none"
                stroke="#1F4BD8"
                strokeWidth="2"
                strokeLinecap="round"
                strokeLinejoin="round"
              />
              {trendPoints.map((point) => (
                <circle
                  key={point.date}
                  cx={point.x}
                  cy={point.y}
                  r={point.isToday ? 4 : 3}
                  fill={point.isToday ? "#1F4BD8" : "#fff"}
                  stroke="#1F4BD8"
                  strokeWidth="2"
                />
              ))}
            </svg>
            <div className="trend-labels">
              {metrics.last7Days.map((day) => (
                <span key={day.date}>{day.label}</span>
              ))}
            </div>
            <div className="trend-stat">
              <strong>
                {Math.round(
                  (metrics.last7Days.reduce((sum, day) => sum + day.count, 0) / 7) *
                    10
                ) / 10}
              </strong>
              <span>average check-ins per day</span>
            </div>
          </div>
        </section>
      </div>

      <div className="section-head">
        <span className="num">04</span>
        <div>
          <h2>Records</h2>
          <p>
            {date
              ? `Verified presence for ${formatDate(date)}.`
              : "Verified presence across the selected range."}
          </p>
        </div>
      </div>

      <div className="panel">
        <div className="panel-head">
          <h3>Attendance log</h3>
          <div className="panel-head-actions">
            <div className="search search-sm">
              <Search className="icon" />
              <input
                type="search"
                placeholder="Search person…"
                aria-label="Search attendance"
                value={searchTerm}
                onChange={(event) => setSearchTerm(event.target.value)}
              />
            </div>
            <select
              className="select"
              aria-label="Filter attendance"
              style={{ height: 32, fontSize: 10 }}
              value={filterType}
              onChange={(event) =>
                setFilterType(
                  event.target.value as "all" | "today" | "ontime" | "late"
                )
              }
            >
              <option value="all">All records</option>
              <option value="today">Today</option>
              <option value="ontime">On time</option>
              <option value="late">Late</option>
            </select>
          </div>
        </div>

        {loading ? (
          <div className="loading-state">
            <span className="spinner" />
            Loading attendance records…
          </div>
        ) : filtered.length === 0 ? (
          <div className="empty-state">
            <div className="empty-icon">
              <CalendarCheck2 className="icon" />
            </div>
            <h3>No matching attendance records</h3>
            <p>
              {date
                ? `No check-ins recorded for ${formatDate(date)}.`
                : "As individuals are identified in front of the camera, verified check-in events will appear here."}
            </p>
          </div>
        ) : (
          <div className="table-wrap">
            <table className="data">
              <thead>
                <tr>
                  <th>Person</th>
                  <th className="col-date">Date</th>
                  <th>First in</th>
                  <th className="col-lastseen">Last seen</th>
                  <th className="col-source">Source</th>
                  <th>Status</th>
                </tr>
              </thead>
              <tbody>
                {filtered.map((record, index) => {
                  const parsed = parseTime(record.first_in);
                  const isOnTime = parsed ? parsed.hour < ON_TIME_HOUR : true;
                  const name = record.name || record.person_id;
                  return (
                    <tr key={record.id || `${record.person_id}-${index}`}>
                      <td>
                        <div className="person-cell">
                          <span className="person-avatar">{initials(name)}</span>
                          <div>
                            <div className="person-name">{name}</div>
                            <div className="person-id">{record.person_id}</div>
                          </div>
                        </div>
                      </td>
                      <td className="mono col-date">{formatDate(record.date)}</td>
                      <td className="mono">
                        <span className="inline-time">
                          <Clock className="icon icon-sm" />
                          {parsed ? parsed.display : record.first_in || "—"}
                        </span>
                      </td>
                      <td className="mono col-lastseen">
                        {record.last_seen
                          ? parseTime(record.last_seen)?.display || record.last_seen
                          : "—"}
                      </td>
                      <td className="col-source">
                        {record.source_label || record.source || "camera"}
                      </td>
                      <td>
                        <span
                          className={`chip ${isOnTime ? "chip-success" : "chip-warning"}`}
                        >
                          {isOnTime ? "On time" : "Late"}
                        </span>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}

        <div className="table-foot">
          <span>
            {filtered.length} records · {metrics.onTimeCount} on time ·{" "}
            {metrics.lateCount} late
          </span>
          <span className="mono">All times local</span>
        </div>
      </div>

      {exportError && (
        <div className="notice notice-error" style={{ marginTop: 12 }}>
          {exportError}
        </div>
      )}
    </div>
  );
}
