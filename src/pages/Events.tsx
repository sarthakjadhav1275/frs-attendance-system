import React, { useState, useEffect } from "react";
import { api } from "../api/client";
import { 
  Activity, 
  CheckCircle2, 
  XCircle, 
  AlertCircle, 
  Filter, 
  Loader2,
  Clock,
  Radio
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
}

export default function Events() {
  const [events, setEvents] = useState<EventItem[]>([]);
  const [mode, setMode] = useState("");
  const [decision, setDecision] = useState("");
  const [loading, setLoading] = useState(true);

  const load = async () => {
    setLoading(true);
    try {
      const res = await api.getEvents({
        mode: mode || undefined,
        decision: decision || undefined,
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
  }, [mode, decision]);

  const getBadge = (d: string) => {
    switch (d?.toLowerCase()) {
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
            {d}
          </span>
        );
    }
  };

  return (
    <div className="space-y-5">
      {/* Header */}
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4 pb-2 border-b border-[#1d2230]">
        <div>
          <div className="flex items-center gap-2.5">
            <h1 className="text-lg font-semibold tracking-tight text-[#f3f4f8]">
              Security & Decision Audit
            </h1>
            <span className="text-[11px] font-mono px-2 py-0.5 rounded bg-[#181b24] border border-[#2a3144] text-[#9aa3b8]">
              {events.length} records
            </span>
          </div>
          <p className="text-xs text-[#9aa3b8] mt-0.5">
            Historical trace of face detector, liveness scoring, and recognition matching events.
          </p>
        </div>

        {/* Filters */}
        <div className="flex items-center gap-2">
          <div className="flex items-center gap-1.5 px-2.5 py-1.5 bg-[#090a0f] border border-[#1d2230] rounded-lg text-xs font-mono text-[#5c657a]">
            <Filter className="w-3.5 h-3.5" />
            <span>Filter:</span>
          </div>

          <select
            value={mode}
            onChange={(e) => setMode(e.target.value)}
            className="px-2.5 py-1.5 bg-[#090a0f] border border-[#1d2230] rounded-lg text-xs font-mono text-[#f3f4f8] focus:outline-none focus:border-[#2a3144] cursor-pointer"
          >
            <option value="" className="bg-[#12141c] text-[#f3f4f8]">All Modes</option>
            <option value="attendance" className="bg-[#12141c] text-[#f3f4f8]">Attendance Mode</option>
            <option value="entry" className="bg-[#12141c] text-[#f3f4f8]">Entry Access Mode</option>
          </select>

          <select
            value={decision}
            onChange={(e) => setDecision(e.target.value)}
            className="px-2.5 py-1.5 bg-[#090a0f] border border-[#1d2230] rounded-lg text-xs font-mono text-[#f3f4f8] focus:outline-none focus:border-[#2a3144] cursor-pointer"
          >
            <option value="" className="bg-[#12141c] text-[#f3f4f8]">All Decisions</option>
            <option value="allow" className="bg-[#12141c] text-[#f3f4f8]">Allow</option>
            <option value="deny" className="bg-[#12141c] text-[#f3f4f8]">Deny</option>
            <option value="gating" className="bg-[#12141c] text-[#f3f4f8]">Gating</option>
          </select>
        </div>
      </div>

      {/* Events Table */}
      <div className="bg-[#12141c] border border-[#1d2230] rounded-xl overflow-hidden shadow-xs">
        <div className="overflow-x-auto">
          <table className="w-full text-left border-collapse text-xs">
            <thead>
              <tr className="border-b border-[#1d2230] bg-[#0c0e14] text-[11px] font-medium uppercase tracking-wider text-[#9aa3b8]">
                <th className="py-2.5 px-4">Timestamp</th>
                <th className="py-2.5 px-4">Mode</th>
                <th className="py-2.5 px-4">Person ID</th>
                <th className="py-2.5 px-4">Decision</th>
                <th className="py-2.5 px-4">Match Score (τ)</th>
                <th className="py-2.5 px-4">Margin Δ</th>
                <th className="py-2.5 px-4">Liveness</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[#1d2230] font-mono text-xs">
              {loading ? (
                <tr>
                  <td colSpan={7} className="py-12 text-center text-[#5c657a]">
                    <Loader2 className="w-5 h-5 animate-spin mx-auto mb-2 text-[#5c657a]" />
                    <p className="text-xs font-mono">Loading event audit log...</p>
                  </td>
                </tr>
              ) : events.length === 0 ? (
                <tr>
                  <td colSpan={7} className="py-14 text-center">
                    <Activity className="w-8 h-8 text-[#5c657a] mx-auto mb-2.5 opacity-60" />
                    <h3 className="text-xs font-semibold text-[#f3f4f8]">No events recorded</h3>
                    <p className="text-[11px] text-[#5c657a] mt-1 max-w-sm mx-auto">
                      Events generated by the face recognition pipeline will be captured here in real-time.
                    </p>
                  </td>
                </tr>
              ) : (
                events.map((ev) => (
                  <tr key={ev.id} className="hover:bg-[#181b24] transition-colors">
                    <td className="py-3 px-4 text-[#5c657a] whitespace-nowrap">
                      <div className="flex items-center gap-1.5">
                        <Clock className="w-3.5 h-3.5 text-[#5c657a]" />
                        <span className="font-mono text-xs text-[#9aa3b8] tabular-nums">{ev.ts}</span>
                      </div>
                    </td>
                    <td className="py-3 px-4 capitalize text-[#9aa3b8]">
                      <span className="px-2 py-0.5 rounded bg-[#181b24] text-[#9aa3b8] text-[11px] font-mono border border-[#2a3144]">
                        {ev.mode}
                      </span>
                    </td>
                    <td className="py-3 px-4 text-[#f3f4f8] font-medium">
                      {ev.person_id ? (
                        <span className="font-mono text-xs">{ev.person_id}</span>
                      ) : (
                        <span className="text-[#5c657a] italic font-normal text-xs">Unidentified</span>
                      )}
                    </td>
                    <td className="py-3 px-4">
                      {getBadge(ev.decision)}
                    </td>
                    <td className="py-3 px-4 text-[#f3f4f8] tabular-nums font-semibold">
                      {ev.score !== null && ev.score !== undefined ? ev.score.toFixed(3) : "—"}
                    </td>
                    <td className="py-3 px-4 text-[#9aa3b8] tabular-nums">
                      {ev.margin !== null && ev.margin !== undefined ? ev.margin.toFixed(3) : "—"}
                    </td>
                    <td className="py-3 px-4 text-[#9aa3b8] tabular-nums">
                      {ev.liveness !== null && ev.liveness !== undefined ? ev.liveness.toFixed(3) : "—"}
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
