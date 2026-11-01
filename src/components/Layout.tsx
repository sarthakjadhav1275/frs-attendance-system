import React, { ReactNode, useEffect, useState } from "react";
import { Link, useLocation } from "react-router-dom";
import { useAuth } from "../contexts/AuthContext";
import { 
  Camera, 
  Users, 
  CalendarCheck2, 
  Activity, 
  Sliders, 
  LogOut,
  Shield,
  Circle
} from "lucide-react";
import { api, SystemStats } from "../api/client";

interface LayoutProps {
  children: ReactNode;
}

const navItems = [
  { to: "/live", label: "Live Monitor", icon: Camera },
  { to: "/people", label: "People & Enroll", icon: Users },
  { to: "/attendance", label: "Attendance Ledger", icon: CalendarCheck2 },
  { to: "/events", label: "Security Audit", icon: Activity },
  { to: "/settings", label: "System Config", icon: Sliders },
];

export default function Layout({ children }: LayoutProps) {
  const { logout } = useAuth();
  const location = useLocation();
  const [stats, setStats] = useState<SystemStats | null>(null);

  useEffect(() => {
    api.getStats().then(setStats).catch(() => {});
    const interval = setInterval(() => {
      api.getStats().then(setStats).catch(() => {});
    }, 8000);
    return () => clearInterval(interval);
  }, []);

  const isDoorUnlocked = stats?.door_state === "open" || stats?.door_state === "unlocked";

  return (
    <div className="min-h-screen bg-[#090a0f] text-[#f3f4f8] flex font-sans antialiased">
      {/* Sidebar Navigation */}
      <aside className="w-60 bg-[#12141c] border-r border-[#1d2230] flex flex-col justify-between p-4 select-none shrink-0 z-20">
        <div>
          {/* Brand Header */}
          <div className="flex items-center gap-2.5 px-2 py-2 mb-6 border-b border-[#1d2230] pb-4">
            <div className="w-8 h-8 rounded-lg bg-[#181b24] border border-[#2a3144] flex items-center justify-center text-[#00e599] shrink-0">
              <Shield className="w-4 h-4 text-[#00e599] stroke-[2.2]" />
            </div>
            <div className="min-w-0">
              <div className="text-sm font-semibold tracking-tight text-[#f3f4f8] flex items-center gap-1.5">
                FRS Studio
                <span className="text-[10px] font-mono px-1.5 py-0.2 rounded bg-[#181b24] text-[#9aa3b8] font-medium border border-[#2a3144]">
                  v1.0
                </span>
              </div>
              <p className="text-[11px] text-[#5c657a] truncate font-mono">Vision Attendance & Entry</p>
            </div>
          </div>

          {/* Navigation Links */}
          <nav className="space-y-1">
            {navItems.map((item) => {
              const Icon = item.icon;
              const isActive = location.pathname === item.to;
              return (
                <Link
                  key={item.to}
                  to={item.to}
                  className={`flex items-center gap-2.5 px-3 py-2 rounded-lg text-xs font-medium transition-colors duration-150 ${
                    isActive
                      ? "bg-[#181b24] text-[#f3f4f8] border border-[#2a3144] shadow-xs"
                      : "text-[#9aa3b8] hover:text-[#f3f4f8] hover:bg-[#181b24]/50 border border-transparent"
                  }`}
                >
                  <Icon className={`w-3.5 h-3.5 ${isActive ? "text-[#00e599]" : "text-[#5c657a]"}`} />
                  <span>{item.label}</span>
                </Link>
              );
            })}
          </nav>
        </div>

        {/* Sidebar Footer */}
        <div className="pt-4 border-t border-[#1d2230] space-y-3">
          {/* Hardware & Pipeline Telemetry */}
          <div className="bg-[#090a0f] border border-[#1d2230] rounded-lg p-2.5 space-y-1.5 text-xs">
            <div className="flex items-center justify-between">
              <div className="flex items-center gap-1.5 text-[11px] text-[#9aa3b8]">
                <span className={`w-1.5 h-1.5 rounded-full ${stats?.camera_active ? "bg-[#00e599] animate-pulse" : "bg-[#5c657a]"}`}></span>
                <span className="font-medium">{stats?.camera_active ? "Camera Online" : "Camera Standby"}</span>
              </div>
              <span className="text-[10px] font-mono px-1.5 py-0.5 rounded bg-[#12141c] border border-[#1d2230] text-[#9aa3b8] capitalize">
                {stats?.mode || "Attendance"}
              </span>
            </div>
            <div className="flex items-center justify-between text-[10px] font-mono text-[#5c657a]">
              <span>ENROLLED: {stats?.enrolled_count ?? 0}</span>
              <span className={`px-1.5 py-0.2 rounded border font-semibold uppercase ${
                isDoorUnlocked
                  ? "bg-[#00e599]/20 text-[#00e599] border-[#00e599]/40"
                  : "bg-[#181b24] text-[#9aa3b8] border-[#2a3144]"
              }`}>
                {isDoorUnlocked ? "UNLOCKED" : "LOCKED"}
              </span>
            </div>
          </div>

          {/* User Sign Out */}
          <button
            onClick={logout}
            className="w-full flex items-center justify-between px-3 py-2 rounded-lg text-xs font-mono text-[#9aa3b8] hover:text-[#ff3b5c] hover:bg-[#ff3b5c]/10 border border-transparent hover:border-[#ff3b5c]/30 transition-colors duration-150 cursor-pointer"
          >
            <span>Sign Out</span>
            <LogOut className="w-3.5 h-3.5" />
          </button>
        </div>
      </aside>

      {/* Main Content Viewport */}
      <main className="flex-1 overflow-y-auto p-6 lg:p-8 bg-[#090a0f]">
        <div className="max-w-7xl mx-auto">
          {children}
        </div>
      </main>
    </div>
  );
}
