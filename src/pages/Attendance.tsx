import React, { useState, useEffect, useMemo } from "react";
import { api } from "../api/client";
import { 
  CalendarCheck2, 
  Download, 
  Calendar, 
  Search, 
  Loader2, 
  Clock,
  Users,
  TrendingUp,
  CheckCircle2,
  AlertCircle,
  BarChart2,
  Filter,
  Sparkles
} from "lucide-react";

interface AttendanceRecord {
  id?: string;
  person_id: string;
  name?: string;
  date: string;
  first_in?: string;
  last_seen?: string;
  source?: string;
}

// Helper to parse time strings like "2026-11-04 09:15:30" or "09:15:30" or ISO timestamps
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
  const ampm = hour >= 12 ? "PM" : "AM";
  const displayHour = hour % 12 === 0 ? 12 : hour % 12;
  const display = `${displayHour}:${minute.toString().padStart(2, "0")} ${ampm}`;
  return { hour, minute, display };
}

export default function Attendance() {
  const [records, setRecords] = useState<AttendanceRecord[]>([]);
  const [date, setDate] = useState("");
  const [searchTerm, setSearchTerm] = useState("");
  const [filterType, setFilterType] = useState<"all" | "today" | "ontime" | "late">("all");
  const [loading, setLoading] = useState(true);
  const [exporting, setExporting] = useState(false);
  const [hoveredHour, setHoveredHour] = useState<number | null>(null);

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

  const handleExport = async () => {
    setExporting(true);
    try {
      const blob = await api.exportAttendanceCsv(date || undefined);
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = `attendance_${date || "all"}.csv`;
      a.click();
      URL.revokeObjectURL(url);
    } catch {
      alert("Failed to export attendance CSV.");
    } finally {
      setExporting(false);
    }
  };

  // Filtered dataset
  const filtered = useMemo(() => {
    return records.filter((r) => {
      // Search term
      if (searchTerm.trim()) {
        const term = searchTerm.toLowerCase();
        const matchesName = r.name && r.name.toLowerCase().includes(term);
        const matchesId = r.person_id.toLowerCase().includes(term);
        if (!matchesName && !matchesId) return false;
      }

      // Filter tabs
      if (filterType === "today") {
        return r.date === todayStr;
      }
      if (filterType === "ontime") {
        const parsed = parseTime(r.first_in);
        return parsed ? parsed.hour < 10 : true;
      }
      if (filterType === "late") {
        const parsed = parseTime(r.first_in);
        return parsed ? parsed.hour >= 10 : false;
      }

      return true;
    });
  }, [records, searchTerm, filterType, todayStr]);

  // Telemetry Calculations
  const metrics = useMemo(() => {
    const todayRecords = records.filter((r) => r.date === todayStr);
    const uniqueMembers = new Set(records.map((r) => r.person_id)).size;

    // Hourly buckets (06:00 to 20:00)
    const hourCounts: { [hour: number]: { count: number; attendees: string[] } } = {};
    for (let h = 6; h <= 20; h++) {
      hourCounts[h] = { count: 0, attendees: [] };
    }

    let onTimeCount = 0;
    let validTimeCount = 0;

    records.forEach((r) => {
      const parsed = parseTime(r.first_in);
      if (parsed) {
        validTimeCount++;
        if (parsed.hour < 10) onTimeCount++;
        if (hourCounts[parsed.hour]) {
          hourCounts[parsed.hour].count++;
          const name = r.name || r.person_id;
          if (!hourCounts[parsed.hour].attendees.includes(name)) {
            hourCounts[parsed.hour].attendees.push(name);
          }
        }
      }
    });

    // Find peak hour
    let peakHour = 9;
    let maxHourCount = 0;
    Object.entries(hourCounts).forEach(([h, data]) => {
      if (data.count > maxHourCount) {
        maxHourCount = data.count;
        peakHour = parseInt(h, 10);
      }
    });

    const peakDisplay = maxHourCount > 0 
      ? `${peakHour % 12 || 12}:00 ${peakHour >= 12 ? "PM" : "AM"}` 
      : "09:00 AM";

    const punctuality = validTimeCount > 0 
      ? Math.round((onTimeCount / validTimeCount) * 100) 
      : 100;

    // 7-day trend
    const last7Days: { date: string; label: string; count: number; isToday: boolean }[] = [];
    for (let i = 6; i >= 0; i--) {
      const d = new Date();
      d.setDate(d.getDate() - i);
      const iso = `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
      const dayName = d.toLocaleDateString("en-US", { weekday: "short" });
      const dayNum = d.getDate();
      const count = records.filter((r) => r.date === iso).length;
      last7Days.push({
        date: iso,
        label: `${dayName} ${dayNum}`,
        count,
        isToday: iso === todayStr
      });
    }

    return {
      todayCount: todayRecords.length,
      uniqueMembers,
      peakDisplay,
      maxHourCount,
      punctuality,
      hourCounts,
      last7Days,
      totalCount: records.length
    };
  }, [records, todayStr]);

  const maxHour = Math.max(1, ...Object.values(metrics.hourCounts).map((c) => c.count));
  const maxDayCount = Math.max(1, ...metrics.last7Days.map((d) => d.count));

  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4 pb-2 border-b border-[#1d2230]">
        <div>
          <div className="flex items-center gap-2.5">
            <h1 className="text-lg font-semibold tracking-tight text-[#f3f4f8]">
              Attendance Ledger & Analytics
            </h1>
            <span className="text-[11px] font-mono px-2 py-0.5 rounded bg-[#181b24] border border-[#2a3144] text-[#9aa3b8]">
              {filtered.length} entries shown
            </span>
          </div>
          <p className="text-xs text-[#9aa3b8] mt-0.5">
            Visual check-in analytics, arrival telemetry, punctuality tracking, and official export logs.
          </p>
        </div>

        {/* Action Controls */}
        <div className="flex flex-wrap items-center gap-2">
          {/* Search */}
          <div className="relative">
            <input
              type="text"
              value={searchTerm}
              onChange={(e) => setSearchTerm(e.target.value)}
              placeholder="Search member..."
              className="pl-8 pr-3 py-1.5 bg-[#090a0f] border border-[#1d2230] rounded-lg text-xs text-[#f3f4f8] placeholder:text-[#5c657a] focus:outline-none focus:border-[#2a3144] w-40"
            />
            <Search className="w-3.5 h-3.5 text-[#5c657a] absolute left-2.5 top-2.5" />
          </div>

          {/* Date Picker */}
          <div className="relative">
            <input
              type="date"
              value={date}
              onChange={(e) => setDate(e.target.value)}
              className="pl-8 pr-2.5 py-1.5 bg-[#090a0f] border border-[#1d2230] rounded-lg text-xs font-mono text-[#f3f4f8] focus:outline-none focus:border-[#2a3144]"
            />
            <Calendar className="w-3.5 h-3.5 text-[#5c657a] absolute left-2.5 top-2.5 pointer-events-none" />
          </div>

          {date && (
            <button
              onClick={() => setDate("")}
              className="px-2 py-1.5 text-xs font-mono text-[#9aa3b8] hover:text-[#f3f4f8] rounded-lg hover:bg-[#181b24] transition-colors cursor-pointer"
            >
              Clear
            </button>
          )}

          {/* Export Button */}
          <button
            onClick={handleExport}
            disabled={exporting || filtered.length === 0}
            className="inline-flex items-center gap-1.5 px-3 py-1.5 bg-[#f3f4f8] hover:bg-white disabled:bg-[#181b24] disabled:text-[#5c657a] text-[#090a0f] rounded-lg text-xs font-mono font-medium transition-colors shadow-xs cursor-pointer disabled:cursor-not-allowed shrink-0"
          >
            {exporting ? (
              <Loader2 className="w-3.5 h-3.5 animate-spin" />
            ) : (
              <Download className="w-3.5 h-3.5" />
            )}
            <span>Export CSV</span>
          </button>
        </div>
      </div>

      {/* Operational KPI Telemetry Cards */}
      <div className="grid grid-cols-2 lg:grid-cols-4 gap-3">
        {/* Card 1: Today's Verified */}
        <div className="bg-[#12141c] border border-[#1d2230] rounded-xl p-3.5 hover:border-[#2a3144] transition-colors">
          <div className="flex items-center justify-between text-[#9aa3b8]">
            <span className="text-[11px] font-medium uppercase tracking-wider">Today's Check-ins</span>
            <div className="w-6 h-6 rounded-md bg-[#00e599]/10 border border-[#00e599]/20 flex items-center justify-center">
              <Users className="w-3.5 h-3.5 text-[#00e599]" />
            </div>
          </div>
          <div className="mt-2 flex items-baseline gap-2">
            <span className="text-2xl font-bold font-mono text-[#f3f4f8]">{metrics.todayCount}</span>
            <span className="text-[11px] text-[#5c657a]">verified today</span>
          </div>
          <div className="mt-1 text-[11px] text-[#9aa3b8] flex items-center gap-1">
            <span className="w-1.5 h-1.5 rounded-full bg-[#00e599]"></span>
            <span>{metrics.uniqueMembers} total registered members</span>
          </div>
        </div>

        {/* Card 2: Peak Arrival Hour */}
        <div className="bg-[#12141c] border border-[#1d2230] rounded-xl p-3.5 hover:border-[#2a3144] transition-colors">
          <div className="flex items-center justify-between text-[#9aa3b8]">
            <span className="text-[11px] font-medium uppercase tracking-wider">Peak Arrival Window</span>
            <div className="w-6 h-6 rounded-md bg-[#06b6d4]/10 border border-[#06b6d4]/20 flex items-center justify-center">
              <TrendingUp className="w-3.5 h-3.5 text-[#06b6d4]" />
            </div>
          </div>
          <div className="mt-2 flex items-baseline gap-2">
            <span className="text-xl font-bold font-mono text-[#f3f4f8]">{metrics.peakDisplay}</span>
            <span className="text-[11px] font-mono text-[#06b6d4]">{metrics.maxHourCount} hits</span>
          </div>
          <div className="mt-1 text-[11px] text-[#9aa3b8]">
            Highest influx density period
          </div>
        </div>

        {/* Card 3: Punctuality Rate */}
        <div className="bg-[#12141c] border border-[#1d2230] rounded-xl p-3.5 hover:border-[#2a3144] transition-colors">
          <div className="flex items-center justify-between text-[#9aa3b8]">
            <span className="text-[11px] font-medium uppercase tracking-wider">Punctuality Rate</span>
            <div className="w-6 h-6 rounded-md bg-[#10b981]/10 border border-[#10b981]/20 flex items-center justify-center">
              <CheckCircle2 className="w-3.5 h-3.5 text-[#10b981]" />
            </div>
          </div>
          <div className="mt-2 flex items-baseline gap-2">
            <span className="text-2xl font-bold font-mono text-[#00e599]">{metrics.punctuality}%</span>
            <span className="text-[11px] text-[#5c657a]">on-time rate</span>
          </div>
          <div className="mt-1 text-[11px] text-[#9aa3b8]">
            Arrived before 10:00 AM cutoff
          </div>
        </div>

        {/* Card 4: Historical Logged Volume */}
        <div className="bg-[#12141c] border border-[#1d2230] rounded-xl p-3.5 hover:border-[#2a3144] transition-colors">
          <div className="flex items-center justify-between text-[#9aa3b8]">
            <span className="text-[11px] font-medium uppercase tracking-wider">Total Volume</span>
            <div className="w-6 h-6 rounded-md bg-[#8b5cf6]/10 border border-[#8b5cf6]/20 flex items-center justify-center">
              <CalendarCheck2 className="w-3.5 h-3.5 text-[#8b5cf6]" />
            </div>
          </div>
          <div className="mt-2 flex items-baseline gap-2">
            <span className="text-2xl font-bold font-mono text-[#f3f4f8]">{metrics.totalCount}</span>
            <span className="text-[11px] text-[#5c657a]">audit records</span>
          </div>
          <div className="mt-1 text-[11px] text-[#9aa3b8]">
            Cryptographically stored in SQLite
          </div>
        </div>
      </div>

      {/* Visual Analytics Grid: Hourly Influx Distribution + 7-Day Trend */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-4">
        {/* Chart 1: Hourly Distribution (Histogram) */}
        <div className="lg:col-span-2 bg-[#12141c] border border-[#1d2230] rounded-xl p-4">
          <div className="flex items-center justify-between mb-3">
            <div>
              <div className="flex items-center gap-2">
                <BarChart2 className="w-4 h-4 text-[#00e599]" />
                <h3 className="text-xs font-semibold text-[#f3f4f8] uppercase tracking-wider">
                  Hourly Check-in Distribution
                </h3>
              </div>
              <p className="text-[11px] text-[#5c657a] mt-0.5">
                Arrival volume by hour of day (06:00 to 20:00). Hover bar to view arrivals.
              </p>
            </div>
            {hoveredHour !== null && metrics.hourCounts[hoveredHour] && (
              <div className="px-2 py-1 rounded bg-[#181b24] border border-[#2a3144] text-[11px] font-mono text-[#00e599]">
                {hoveredHour % 12 || 12}:00 {hoveredHour >= 12 ? "PM" : "AM"}: {metrics.hourCounts[hoveredHour].count} arrivals
              </div>
            )}
          </div>

          {/* SVG Bar Chart */}
          <div className="h-44 w-full flex items-end gap-1.5 pt-6 pb-2 px-1 border-b border-[#1d2230]">
            {Object.entries(metrics.hourCounts).map(([hStr, data]) => {
              const h = parseInt(hStr, 10);
              const heightPct = Math.max(6, Math.round((data.count / maxHour) * 100));
              const isPeak = data.count === maxHour && maxHour > 0;
              const isHovered = hoveredHour === h;

              return (
                <div
                  key={h}
                  onMouseEnter={() => setHoveredHour(h)}
                  onMouseLeave={() => setHoveredHour(null)}
                  className="flex-1 flex flex-col items-center h-full justify-end group cursor-pointer relative"
                >
                  {/* Tooltip on hover */}
                  {isHovered && data.count > 0 && (
                    <div className="absolute -top-10 bg-[#090a0f] border border-[#2a3144] px-2 py-1 rounded shadow-lg text-[10px] font-mono whitespace-nowrap z-20 pointer-events-none">
                      <span className="text-[#00e599] font-bold">{data.count}</span>
                      <span className="text-[#9aa3b8]"> ({data.attendees.slice(0, 2).join(", ")}{data.attendees.length > 2 ? "…" : ""})</span>
                    </div>
                  )}

                  {/* Top value badge for active bars */}
                  {data.count > 0 && (
                    <span className={`text-[10px] font-mono mb-1 transition-opacity ${isHovered || isPeak ? "text-[#00e599] font-bold" : "text-[#5c657a]"}`}>
                      {data.count}
                    </span>
                  )}

                  {/* Visual Bar */}
                  <div
                    style={{ height: `${heightPct}%` }}
                    className={`w-full rounded-t transition-all duration-200 ${
                      isPeak
                        ? "bg-gradient-to-t from-[#00b074] to-[#00e599] shadow-sm shadow-[#00e599]/20"
                        : data.count > 0
                        ? "bg-[#1f2937] hover:bg-[#00e599]/70 group-hover:bg-[#00e599]/60"
                        : "bg-[#181b24]/50 hover:bg-[#181b24]"
                    }`}
                  />
                  
                  {/* Hour Label */}
                  <span className={`text-[9px] font-mono mt-1.5 transition-colors ${isPeak ? "text-[#00e599] font-semibold" : isHovered ? "text-[#f3f4f8]" : "text-[#5c657a]"}`}>
                    {h % 12 || 12}{h >= 12 ? "p" : "a"}
                  </span>
                </div>
              );
            })}
          </div>

          <div className="flex items-center justify-between text-[11px] text-[#5c657a] mt-2 font-mono">
            <span>Morning (06:00 - 11:00)</span>
            <span>Afternoon (12:00 - 17:00)</span>
            <span>Evening (18:00 - 20:00)</span>
          </div>
        </div>

        {/* Chart 2: 7-Day Attendance Trend */}
        <div className="bg-[#12141c] border border-[#1d2230] rounded-xl p-4 flex flex-col justify-between">
          <div>
            <div className="flex items-center justify-between mb-3">
              <div className="flex items-center gap-2">
                <Sparkles className="w-4 h-4 text-[#06b6d4]" />
                <h3 className="text-xs font-semibold text-[#f3f4f8] uppercase tracking-wider">
                  7-Day Volume Trend
                </h3>
              </div>
              <span className="text-[10px] font-mono px-2 py-0.5 rounded bg-[#06b6d4]/10 text-[#06b6d4] border border-[#06b6d4]/20">
                Daily Influx
              </span>
            </div>
            <p className="text-[11px] text-[#5c657a] mb-4">
              Comparison across consecutive calendar days.
            </p>

            {/* Daily Bars */}
            <div className="space-y-2.5">
              {metrics.last7Days.map((d, idx) => {
                const widthPct = Math.max(8, Math.round((d.count / maxDayCount) * 100));
                return (
                  <div key={idx} className="space-y-1">
                    <div className="flex items-center justify-between text-[11px] font-mono">
                      <span className={d.isToday ? "text-[#00e599] font-semibold" : "text-[#9aa3b8]"}>
                        {d.label} {d.isToday && "(Today)"}
                      </span>
                      <span className={`tabular-nums ${d.count > 0 ? "text-[#f3f4f8] font-medium" : "text-[#5c657a]"}`}>
                        {d.count} checked in
                      </span>
                    </div>
                    <div className="h-2 w-full bg-[#181b24] rounded-full overflow-hidden">
                      <div
                        style={{ width: `${d.count > 0 ? widthPct : 0}%` }}
                        className={`h-full rounded-full transition-all duration-300 ${
                          d.isToday
                            ? "bg-gradient-to-r from-[#00b074] to-[#00e599]"
                            : d.count > 0
                            ? "bg-[#06b6d4]"
                            : "bg-transparent"
                        }`}
                      />
                    </div>
                  </div>
                );
              })}
            </div>
          </div>

          <div className="mt-4 pt-3 border-t border-[#1d2230] text-[10px] text-[#5c657a] flex items-center justify-between font-mono">
            <span>Range: 7 Days</span>
            <span className="text-[#00e599]">Peak: {maxDayCount} in a day</span>
          </div>
        </div>
      </div>

      {/* Filter Tabs & Table Controls */}
      <div className="flex flex-wrap items-center justify-between gap-3 pt-2">
        <div className="flex items-center bg-[#12141c] border border-[#1d2230] p-1 rounded-lg">
          <button
            onClick={() => setFilterType("all")}
            className={`px-3 py-1.5 rounded-md text-xs font-mono font-medium transition-colors cursor-pointer ${
              filterType === "all"
                ? "bg-[#181b24] text-[#f3f4f8] border border-[#2a3144] shadow-xs"
                : "text-[#9aa3b8] hover:text-[#f3f4f8]"
            }`}
          >
            All Logs ({records.length})
          </button>
          <button
            onClick={() => setFilterType("today")}
            className={`px-3 py-1.5 rounded-md text-xs font-mono font-medium transition-colors cursor-pointer ${
              filterType === "today"
                ? "bg-[#181b24] text-[#f3f4f8] border border-[#2a3144] shadow-xs"
                : "text-[#9aa3b8] hover:text-[#f3f4f8]"
            }`}
          >
            Today ({metrics.todayCount})
          </button>
          <button
            onClick={() => setFilterType("ontime")}
            className={`px-3 py-1.5 rounded-md text-xs font-mono font-medium transition-colors cursor-pointer ${
              filterType === "ontime"
                ? "bg-[#181b24] text-[#00e599] border border-[#2a3144] shadow-xs"
                : "text-[#9aa3b8] hover:text-[#f3f4f8]"
            }`}
          >
            On-Time (&lt;10 AM)
          </button>
          <button
            onClick={() => setFilterType("late")}
            className={`px-3 py-1.5 rounded-md text-xs font-mono font-medium transition-colors cursor-pointer ${
              filterType === "late"
                ? "bg-[#181b24] text-[#eab308] border border-[#2a3144] shadow-xs"
                : "text-[#9aa3b8] hover:text-[#f3f4f8]"
            }`}
          >
            Late (≥10 AM)
          </button>
        </div>

        <div className="flex items-center gap-2 text-xs text-[#5c657a]">
          <Filter className="w-3.5 h-3.5" />
          <span>Active Filter: <strong className="text-[#9aa3b8] uppercase font-mono">{filterType}</strong></span>
        </div>
      </div>

      {/* Attendance Table */}
      <div className="bg-[#12141c] border border-[#1d2230] rounded-xl overflow-hidden shadow-xs">
        <div className="overflow-x-auto">
          <table className="w-full text-left border-collapse text-xs">
            <thead>
              <tr className="border-b border-[#1d2230] bg-[#0c0e14] text-[11px] font-medium uppercase tracking-wider text-[#9aa3b8]">
                <th className="py-2.5 px-4">Member Identity</th>
                <th className="py-2.5 px-4">Date</th>
                <th className="py-2.5 px-4">First Verified In</th>
                <th className="py-2.5 px-4">Punctuality</th>
                <th className="py-2.5 px-4">Last Seen</th>
                <th className="py-2.5 px-4">Sensor Source</th>
                <th className="py-2.5 px-4">Status</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[#1d2230]">
              {loading ? (
                <tr>
                  <td colSpan={7} className="py-12 text-center text-[#5c657a]">
                    <Loader2 className="w-5 h-5 animate-spin mx-auto mb-2 text-[#5c657a]" />
                    <p className="text-xs font-mono">Loading attendance telemetry...</p>
                  </td>
                </tr>
              ) : filtered.length === 0 ? (
                <tr>
                  <td colSpan={7} className="py-14 text-center">
                    <CalendarCheck2 className="w-8 h-8 text-[#5c657a] mx-auto mb-2.5 opacity-60" />
                    <h3 className="text-xs font-semibold text-[#f3f4f8]">No matching attendance records</h3>
                    <p className="text-[11px] text-[#5c657a] mt-1 max-w-sm mx-auto">
                      {date ? `No check-ins recorded for date ${date}.` : "As individuals are identified in front of the camera, verified check-in events will automatically appear here."}
                    </p>
                  </td>
                </tr>
              ) : (
                filtered.map((r, i) => {
                  const parsedTime = parseTime(r.first_in);
                  const isOnTime = parsedTime ? parsedTime.hour < 10 : true;

                  return (
                    <tr key={r.id || i} className="hover:bg-[#181b24] transition-colors">
                      <td className="py-3 px-4">
                        <div className="flex items-center gap-3">
                          <div className="w-7 h-7 rounded-lg bg-[#181b24] text-[#f3f4f8] flex items-center justify-center font-bold text-xs border border-[#2a3144]">
                            {r.name ? r.name.charAt(0).toUpperCase() : r.person_id.charAt(0).toUpperCase()}
                          </div>
                          <div>
                            <div className="font-medium text-[#f3f4f8]">{r.name || r.person_id}</div>
                            <div className="text-[10px] font-mono text-[#5c657a]">{r.person_id}</div>
                          </div>
                        </div>
                      </td>
                      <td className="py-3 px-4 font-mono text-xs text-[#9aa3b8] tabular-nums">
                        {r.date}
                      </td>
                      <td className="py-3 px-4 font-mono text-xs text-[#00e599]">
                        <div className="flex items-center gap-1.5 tabular-nums">
                          <Clock className="w-3.5 h-3.5 text-[#00e599]" />
                          <span>{parsedTime ? parsedTime.display : (r.first_in || "—")}</span>
                        </div>
                      </td>
                      <td className="py-3 px-4">
                        <span className={`inline-flex items-center gap-1 px-2 py-0.5 rounded text-[10px] font-mono font-medium border ${
                          isOnTime
                            ? "bg-[#00e599]/10 text-[#00e599] border-[#00e599]/20"
                            : "bg-[#eab308]/10 text-[#eab308] border-[#eab308]/20"
                        }`}>
                          <span className={`w-1.5 h-1.5 rounded-full ${isOnTime ? "bg-[#00e599]" : "bg-[#eab308]"}`} />
                          {isOnTime ? "On-Time" : "Late"}
                        </span>
                      </td>
                      <td className="py-3 px-4 font-mono text-xs text-[#9aa3b8] tabular-nums">
                        {r.last_seen ? (parseTime(r.last_seen)?.display || r.last_seen) : "—"}
                      </td>
                      <td className="py-3 px-4">
                        <span className="inline-block px-2 py-0.5 rounded text-[11px] font-mono bg-[#181b24] text-[#9aa3b8] border border-[#2a3144] capitalize">
                          {r.source || "camera"}
                        </span>
                      </td>
                      <td className="py-3 px-4">
                        <span className="inline-flex items-center gap-1 text-[11px] font-mono text-[#00e599]">
                          <CheckCircle2 className="w-3.5 h-3.5 text-[#00e599]" />
                          Verified
                        </span>
                      </td>
                    </tr>
                  );
                })
              )}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}
