import { useEffect, useState } from "react";
import { useQueryClient } from "@tanstack/react-query";
import { NavLink, Outlet, useLocation } from "react-router-dom";
import { Activity, BarChart3, Brain, Gauge, LayoutDashboard, Menu, Server, Settings, TriangleAlert, Wrench, X } from "lucide-react";
import ConnectionBadge from "../components/ConnectionBadge";
import LiveBadge from "../components/LiveBadge";
import { startLive } from "../services/live";
import { useNotifications } from "../hooks/useNotifications";

export const NAV = [
  { to: "/", label: "Overview", icon: LayoutDashboard },
  { to: "/infrastructure", label: "Infrastructure", icon: Server },
  { to: "/predictions", label: "AI Predictions", icon: Brain },
  { to: "/incidents", label: "Incidents", icon: TriangleAlert },
  { to: "/self-healing", label: "Self-Healing", icon: Wrench },
  { to: "/metrics", label: "Metrics", icon: Gauge },
  { to: "/settings", label: "Settings", icon: Settings },
];

export default function AppLayout() {
  useNotifications();
  const queryClient = useQueryClient();
  useEffect(() => startLive(queryClient), [queryClient]);   // WebSocket live updates (reconnects by itself)
  const [open, setOpen] = useState(false);
  const { pathname } = useLocation();
  const title = NAV.find((n) => n.to === "/" ? pathname === "/" : pathname.startsWith(n.to))?.label ?? "CloudHawk";

  return (
    <div className="min-h-screen lg:grid lg:grid-cols-[240px_1fr]">
      <aside
        className={`${open ? "block" : "hidden"} fixed inset-0 z-20 bg-bg p-4 lg:static lg:block lg:border-r lg:border-edge`}
      >
        <div className="flex items-center justify-between">
          <div className="flex items-center gap-2.5">
            <span className="grid h-9 w-9 place-items-center rounded-lg bg-panel">
              <svg width="22" height="22" viewBox="0 0 32 32" aria-hidden>
                <path d="M4 20 L16 8 L28 20 L22 20 L16 14 L10 20 Z" fill="#5B8CFF" />
                <circle cx="16" cy="23" r="2.5" fill="#34D399" />
              </svg>
            </span>
            <div>
              <div className="font-semibold leading-tight">CloudHawk</div>
              <div className="text-xs text-mute">Reliability platform</div>
            </div>
          </div>
          <button className="lg:hidden" onClick={() => setOpen(false)} aria-label="Close menu"><X /></button>
        </div>
        <nav className="mt-8 space-y-1">
          {NAV.map(({ to, label, icon: Icon }) => (
            <NavLink
              key={to} to={to} end={to === "/"} onClick={() => setOpen(false)}
              className={({ isActive }) =>
                `flex items-center gap-3 rounded-lg px-3 py-2 text-sm transition-colors ${
                  isActive ? "bg-panel text-ink" : "text-mute hover:bg-panel/60 hover:text-ink"
                }`}
            >
              {({ isActive }) => (
                <>
                  <Icon size={17} className={isActive ? "text-blue" : ""} aria-hidden />
                  {label}
                </>
              )}
            </NavLink>
          ))}
          <a href={`${window.location.protocol}//${window.location.hostname}:3001`} target="_blank" rel="noreferrer"
            className="flex items-center gap-3 rounded-lg px-3 py-2 text-sm text-mute transition-colors hover:bg-panel/60 hover:text-ink">
            <BarChart3 size={17} aria-hidden /> Grafana <span className="text-xs">↗</span>
          </a>
        </nav>
        <p className="absolute bottom-4 left-4 flex items-center gap-2 text-xs text-mute">
          <Activity size={12} aria-hidden /> CloudHawk v1.0
        </p>
      </aside>

      <div className="min-w-0">
        <header className="flex items-center justify-between border-b border-edge px-5 py-3">
          <div className="flex items-center gap-3">
            <button className="lg:hidden" onClick={() => setOpen(true)} aria-label="Open menu"><Menu /></button>
            <h1 className="text-lg font-semibold">{title}</h1>
          </div>
          <div className="flex flex-wrap items-center justify-end gap-2"><LiveBadge /><ConnectionBadge /></div>
        </header>
        <main className="p-5"><Outlet /></main>
      </div>
    </div>
  );
}
