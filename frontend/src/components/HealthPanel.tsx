import { useBackendStatus } from "../hooks/useBackendStatus";
import type { Overview } from "../types/api";
import { timeAgo } from "../utils/status";

export default function HealthPanel({ score, system }: { score: number | null; system: Overview["system"] }) {
  const { state } = useBackendStatus();
  const r = 52, c = 2 * Math.PI * r;
  const value = score ?? 0;
  const color = score === null ? "#8893B0" : score >= 80 ? "#34D399" : score >= 60 ? "#FBBF24" : "#F87171";
  const src = system.source === "prometheus" ? "Prometheus" : system.source === "direct-scrape" ? "Direct scrape" : "No data";

  const rows: [string, string, string][] = [
    ["API", state === "offline" ? "Down" : "Up", state === "offline" ? "text-crit" : "text-ok"],
    ["Database", state === "connected" ? "Reachable" : state === "degraded" ? "Down" : "Unknown", state === "connected" ? "text-ok" : state === "degraded" ? "text-crit" : "text-mute"],
    ["Collector", system.collector_enabled ? `every ${system.interval_seconds}s` : "Disabled", system.collector_enabled ? "text-ok" : "text-warn"],
    ["Last collection", timeAgo(system.last_tick), "text-ink"],
    ["Metric source", src, system.source === "prometheus" ? "text-ok" : "text-warn"],
    ["AI models", system.models_ready ? `ready (v${system.model_version})` : "loading", system.models_ready ? "text-ok" : "text-warn"],
  ];
  return (
    <section className="rounded-xl border border-edge bg-panel p-5">
      <h2 className="font-semibold">Infrastructure health</h2>
      <div className="mt-4 flex items-center gap-5">
        <div className="shrink-0">
          <svg width="120" height="120" viewBox="0 0 120 120" role="img" aria-label={score === null ? "No health score yet" : `Health score ${score} out of 100`}>
            <circle cx="60" cy="60" r={r} fill="none" stroke="#25304B" strokeWidth="10" />
            <circle cx="60" cy="60" r={r} fill="none" stroke={color} strokeWidth="10" strokeLinecap="round"
              strokeDasharray={c} strokeDashoffset={c * (1 - value / 100)} transform="rotate(-90 60 60)" />
            <text x="60" y="66" textAnchor="middle" fill="#E7EBF6" fontSize="26" fontWeight="600">{score ?? "–"}</text>
          </svg>
        </div>
        <dl className="flex-1 space-y-1.5 text-sm">
          {rows.map(([k, v, tone]) => (
            <div key={k} className="flex justify-between gap-3"><dt className="text-mute">{k}</dt><dd className={`text-right ${tone}`}>{v}</dd></div>
          ))}
        </dl>
      </div>
      <p className="mt-3 text-xs text-mute">Score = average of (100 − risk) per service; services without a fresh prediction count by status.</p>
    </section>
  );
}
