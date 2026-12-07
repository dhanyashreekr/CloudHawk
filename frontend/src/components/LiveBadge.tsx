import { useLiveStatus, type LiveStatus } from "../services/live";

const copy: Record<LiveStatus, { label: string; dot: string; title: string }> = {
  connecting: { label: "Connecting…", dot: "bg-mute", title: "Opening the live-update connection" },
  live: { label: "Live", dot: "bg-ok animate-pulse", title: "Receiving real-time updates over WebSocket" },
  reconnecting: { label: "Reconnecting", dot: "bg-warn", title: "Live connection lost; retrying. Pages refresh by polling meanwhile." },
  offline: { label: "Polling", dot: "bg-warn", title: "Live updates unavailable; pages refresh by polling every 5-10 s" },
};

export default function LiveBadge() {
  const c = copy[useLiveStatus()];
  return (
    <div role="status" aria-label={`Live updates: ${c.label}`} title={c.title}
      className="flex items-center gap-2 rounded-lg border border-edge bg-panel px-3 py-1.5 text-sm">
      <span className={`h-2 w-2 rounded-full ${c.dot}`} />
      <span>{c.label}</span>
    </div>
  );
}
