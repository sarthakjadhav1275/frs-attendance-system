import React, { useState, useEffect } from "react";
import { api } from "../api/client";
import { 
  CalendarCheck2, 
  Download, 
  Calendar, 
  Search, 
  Loader2, 
  Clock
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

export default function Attendance() {
  const [records, setRecords] = useState<AttendanceRecord[]>([]);
  const [date, setDate] = useState("");
  const [searchTerm, setSearchTerm] = useState("");
  const [loading, setLoading] = useState(true);
  const [exporting, setExporting] = useState(false);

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

  const filtered = records.filter((r) => {
    if (!searchTerm.trim()) return true;
    const term = searchTerm.toLowerCase();
    return (
      r.person_id.toLowerCase().includes(term) ||
      (r.name && r.name.toLowerCase().includes(term))
    );
  });

  return (
    <div className="space-y-5">
      {/* Header */}
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4 pb-2 border-b border-[#1d2230]">
        <div>
          <div className="flex items-center gap-2.5">
            <h1 className="text-lg font-semibold tracking-tight text-[#f3f4f8]">
              Attendance Ledger
            </h1>
            <span className="text-[11px] font-mono px-2 py-0.5 rounded bg-[#181b24] border border-[#2a3144] text-[#9aa3b8]">
              {filtered.length} entries
            </span>
          </div>
          <p className="text-xs text-[#9aa3b8] mt-0.5">
            Verified check-in timestamps, first seen / last seen logs, and CSV reporting.
          </p>
        </div>

        {/* Controls */}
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

      {/* Attendance Table */}
      <div className="bg-[#12141c] border border-[#1d2230] rounded-xl overflow-hidden shadow-xs">
        <div className="overflow-x-auto">
          <table className="w-full text-left border-collapse text-xs">
            <thead>
              <tr className="border-b border-[#1d2230] bg-[#0c0e14] text-[11px] font-medium uppercase tracking-wider text-[#9aa3b8]">
                <th className="py-2.5 px-4">Member</th>
                <th className="py-2.5 px-4">Date</th>
                <th className="py-2.5 px-4">First Verified In</th>
                <th className="py-2.5 px-4">Last Seen</th>
                <th className="py-2.5 px-4">Capture Source</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[#1d2230]">
              {loading ? (
                <tr>
                  <td colSpan={5} className="py-12 text-center text-[#5c657a]">
                    <Loader2 className="w-5 h-5 animate-spin mx-auto mb-2 text-[#5c657a]" />
                    <p className="text-xs font-mono">Loading attendance history...</p>
                  </td>
                </tr>
              ) : filtered.length === 0 ? (
                <tr>
                  <td colSpan={5} className="py-14 text-center">
                    <CalendarCheck2 className="w-8 h-8 text-[#5c657a] mx-auto mb-2.5 opacity-60" />
                    <h3 className="text-xs font-semibold text-[#f3f4f8]">No attendance records found</h3>
                    <p className="text-[11px] text-[#5c657a] mt-1 max-w-sm mx-auto">
                      {date ? `No check-ins recorded for date ${date}.` : "As people are identified in front of the camera, check-in records will automatically populate here."}
                    </p>
                  </td>
                </tr>
              ) : (
                filtered.map((r, i) => (
                  <tr key={i} className="hover:bg-[#181b24] transition-colors">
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
                        <span>{r.first_in ? r.first_in.split(" ")[1] || r.first_in : "—"}</span>
                      </div>
                    </td>
                    <td className="py-3 px-4 font-mono text-xs text-[#9aa3b8] tabular-nums">
                      {r.last_seen ? r.last_seen.split(" ")[1] || r.last_seen : "—"}
                    </td>
                    <td className="py-3 px-4">
                      <span className="inline-block px-2 py-0.5 rounded text-[11px] font-mono bg-[#181b24] text-[#9aa3b8] border border-[#2a3144] capitalize">
                        {r.source || "camera"}
                      </span>
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}
