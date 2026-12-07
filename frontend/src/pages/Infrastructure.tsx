import { useQuery } from "@tanstack/react-query";
import { poll } from "../services/live";
import { Link } from "react-router-dom";
import { Info } from "lucide-react";
import { api } from "../services/api";
import { formatUptime, riskLevel, statusColor, statusDot, timeAgo } from "../utils/status";
import type { MonitoringStatus } from "../types/api";

export default function Infrastructure() {
  const { data, isLoading, isError, refetch } = useQuery({
    queryKey: ["services"], queryFn: api.services, refetchInterval: poll(10_000),
  });

  const mon = useQuery({ queryKey: ["monitoring"], queryFn: api.monitoring, refetchInterval: poll(10_000) });

  if (isLoading) return <p className="text-mute">Loading services…</p>;
  if (isError || !data) {
    return (
      <div className="rounded-xl border border-crit/40 bg-panel p-5">
        <p className="font-medium text-crit">Could not load services.</p>
        <button onClick={() => refetch()} className="mt-3 rounded-lg bg-blue px-3 py-1.5 text-sm font-medium text-bg">Retry</button>
      </div>
    );
  }
  if (data.length === 0) {
    return (
      <div className="rounded-xl border border-dashed border-edge bg-panel p-8 text-center text-sm text-mute">
        No services yet. The collector registers the demo containers when the backend starts (ENABLE_COLLECTOR=true). Check the backend logs.
      </div>
    );
  }

  const seeded = data.some((s) => s.meta?.seeded);
  return (
    <div className="space-y-5">
      {mon.data && <CollectorStrip m={mon.data} />}
      {seeded && (
        <div className="flex items-start gap-2 rounded-xl border border-warn/40 bg-warn/10 px-4 py-3 text-sm text-warn">
          <Info size={16} className="mt-0.5 shrink-0" aria-hidden />
          <span>Some services are seeded and simulated. Their metrics are stored in the database but not measured from real containers.</span>
        </div>
      )}
      <section className="rounded-xl border border-edge bg-panel p-5">
        <div className="overflow-x-auto">
          <table className="w-full min-w-[860px] text-left text-sm">
            <thead className="text-mute">
              <tr>
                {["Service", "Status", "CPU", "Memory", "Network in / out", "Response", "Uptime", "Risk", "Last check"].map((h) => (
                  <th key={h} className="py-2 pr-3 font-medium">{h}</th>
                ))}
              </tr>
            </thead>
            <tbody>
              {data.map((s) => {
                const m = s.latest_metric;
                return (
                  <tr key={s.id} className="border-t border-edge">
                    <td className="py-2.5 pr-3">
                      <Link to={`/infrastructure/${s.id}`} className="font-medium hover:text-blue">{s.service_name}</Link>
                      <div className="text-xs text-mute">{s.container_id ?? "no container id"}</div>
                    </td>
                    <td className="pr-3">
                      <span className={`flex items-center gap-2 capitalize ${statusColor[s.status]}`}>
                        <span className={`h-2 w-2 rounded-full ${statusDot[s.status]}`} />{s.status}
                      </span>
                    </td>
                    <td className="pr-3">{m ? `${m.cpu_usage}%` : "–"}</td>
                    <td className="pr-3">{m ? `${m.memory_usage}%` : "–"}</td>
                    <td className="pr-3">{m ? `${m.network_in} / ${m.network_out} KB/s` : "–"}</td>
                    <td className="pr-3">{m?.response_time != null ? `${m.response_time} ms` : "–"}</td>
                    <td className="pr-3 text-mute">{s.status === "critical" || s.status === "unknown" ? "–" : formatUptime(s.meta?.uptime_seconds)}</td>
                    <td className="pr-3">
                      {s.latest_risk_score == null ? <span className="text-mute" title="Needs at least 5 samples">Collecting…</span> : (
                        <span className={riskLevel(s.latest_risk_score).color}>{s.latest_risk_score.toFixed(0)} · {riskLevel(s.latest_risk_score).label}</span>
                      )}
                    </td>
                    <td className="text-mute">{timeAgo(s.last_health_check)}</td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      </section>
    </div>
  );
}

function CollectorStrip({ m }: { m: MonitoringStatus }) {
  const src = m.targets.map((t) => t.source).find((x) => x !== "none");
  const items: [string, string, string][] = [
    ["Collector", m.collector_enabled ? "running" : "disabled", m.collector_enabled ? "text-ok" : "text-warn"],
    ["Metric source", src === "prometheus" ? "Prometheus" : src === "direct-scrape" ? "direct scrape (Prometheus unreachable)" : "no data yet",
      src === "prometheus" ? "text-ok" : "text-warn"],
    ["Interval", `${m.interval_seconds}s`, "text-ink"],
    ["Last collection", timeAgo(m.last_tick), "text-ink"],
  ];
  return (
    <div className="flex flex-wrap gap-x-6 gap-y-1 rounded-xl border border-edge bg-panel px-4 py-3 text-sm">
      {items.map(([k, v, tone]) => (
        <span key={k}><span className="text-mute">{k}: </span><span className={tone}>{v}</span></span>
      ))}
      {m.last_error && <span className="text-crit">Last error: {m.last_error}</span>}
    </div>
  );
}
