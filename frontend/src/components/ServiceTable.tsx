import { Link } from "react-router-dom";
import type { OverviewService } from "../types/api";
import { riskLevel, statusColor, statusDot } from "../utils/status";

export default function ServiceTable({ services }: { services: OverviewService[] }) {
  return (
    <section className="rounded-xl border border-edge bg-panel p-5">
      <h2 className="font-semibold">Monitored services</h2>
      <div className="mt-3 overflow-x-auto">
        <table className="w-full min-w-[560px] text-left text-sm">
          <thead className="text-mute"><tr>{["Service", "Status", "CPU", "Memory", "Response", "Risk"].map((h) => <th key={h} className="py-2 pr-3 font-medium">{h}</th>)}</tr></thead>
          <tbody>
            {services.map((s) => {
              const risk = s.risk_score == null ? null : riskLevel(s.risk_score);
              return (
                <tr key={s.id} className="border-t border-edge">
                  <td className="py-2.5 pr-3"><Link to={`/infrastructure/${s.id}`} className="hover:text-blue">{s.name}</Link><div className="text-xs text-mute">{s.container_id}</div></td>
                  <td className="pr-3"><span className={`flex items-center gap-2 capitalize ${statusColor[s.status]}`}><span className={`h-2 w-2 rounded-full ${statusDot[s.status]}`} />{s.status}</span></td>
                  <td className="pr-3">{s.cpu != null ? `${s.cpu.toFixed(0)}%` : "–"}</td>
                  <td className="pr-3">{s.memory != null ? `${s.memory.toFixed(0)}%` : "–"}</td>
                  <td className="pr-3">{s.response_ms != null ? `${s.response_ms.toFixed(0)} ms` : "–"}</td>
                  <td className={risk?.color ?? "text-mute"}>{risk ? `${s.risk_score!.toFixed(0)} · ${risk.label}` : "Collecting…"}</td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
    </section>
  );
}
