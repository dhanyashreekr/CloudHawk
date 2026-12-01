import { useQuery } from "@tanstack/react-query";
import { Link } from "react-router-dom";
import { Info } from "lucide-react";
import { api } from "../services/api";
import { statusColor, statusDot, timeAgo } from "../utils/status";

export default function Infrastructure() {
  const { data, isLoading, isError, refetch } = useQuery({
    queryKey: ["services"], queryFn: api.services, refetchInterval: 10_000,
  });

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
        No services registered yet. Set SEED_DEMO_DATA=true in .env, or register one with POST /api/v1/services.
      </div>
    );
  }

  const seeded = data.some((s) => s.meta?.seeded);
  return (
    <div className="space-y-5">
      {seeded && (
        <div className="flex items-start gap-2 rounded-xl border border-warn/40 bg-warn/10 px-4 py-3 text-sm text-warn">
          <Info size={16} className="mt-0.5 shrink-0" aria-hidden />
          <span>Some services are seeded and simulated. Their metrics are stored in the database but not measured from real containers.</span>
        </div>
      )}
      <section className="rounded-xl border border-edge bg-panel p-5">
        <div className="overflow-x-auto">
          <table className="w-full min-w-[720px] text-left text-sm">
            <thead className="text-mute">
              <tr>
                {["Service", "Status", "CPU", "Memory", "Network in / out", "Response", "Risk", "Last check"].map((h) => (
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
                    <td className="pr-3 text-mute" title="AI risk scores arrive in Milestone 4">Pending</td>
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
