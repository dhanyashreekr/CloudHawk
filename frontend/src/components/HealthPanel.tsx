import { useBackendStatus } from "../hooks/useBackendStatus";

interface Props {
  score: number;
}

export default function HealthPanel({ score }: Props) {
  const { state, environment } = useBackendStatus();
  const r = 52;
  const c = 2 * Math.PI * r;
  const color = score >= 80 ? "#34D399" : score >= 60 ? "#FBBF24" : "#F87171";

  const rows: [string, string, string][] = [
    ["API", state === "offline" ? "Down" : "Up", state === "offline" ? "text-crit" : "text-ok"],
    ["Database", state === "connected" ? "Reachable" : state === "degraded" ? "Down" : "Unknown",
      state === "connected" ? "text-ok" : state === "degraded" ? "text-crit" : "text-mute"],
    ["Environment", environment ?? "unknown", "text-ink"],
    ["Monitoring pipeline", "Not built yet", "text-mute"],
  ];

  return (
    <section className="rounded-xl border border-edge bg-panel p-5">
      <h2 className="font-semibold">System health</h2>
      <div className="mt-4 flex items-center gap-5">
        <svg width="120" height="120" viewBox="0 0 120 120" role="img" aria-label={`Health score ${score} out of 100`}>
          <circle cx="60" cy="60" r={r} fill="none" stroke="#25304B" strokeWidth="10" />
          <circle
            cx="60" cy="60" r={r} fill="none" stroke={color} strokeWidth="10" strokeLinecap="round"
            strokeDasharray={c} strokeDashoffset={c * (1 - score / 100)} transform="rotate(-90 60 60)"
          />
          <text x="60" y="66" textAnchor="middle" fill="#E7EBF6" fontSize="26" fontWeight="600">{score}</text>
        </svg>
        <dl className="flex-1 space-y-2 text-sm">
          {rows.map(([k, v, tone]) => (
            <div key={k} className="flex justify-between gap-3">
              <dt className="text-mute">{k}</dt>
              <dd className={tone}>{v}</dd>
            </div>
          ))}
        </dl>
      </div>
    </section>
  );
}
