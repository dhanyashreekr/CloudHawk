import type { DemoService } from "../types/api";
import { riskLevel, statusColor, statusDot } from "../utils/status";

export default function ServiceTable({ services }: { services: DemoService[] }) {
  return (
    <section className="rounded-xl border border-edge bg-panel p-5">
      <h2 className="font-semibold">Monitored services</h2>
      <div className="mt-3 overflow-x-auto">
        <table className="w-full min-w-[560px] text-left text-sm">
          <thead className="text-mute">
            <tr>
              <th className="py-2 font-medium">Service</th>
              <th className="font-medium">Status</th>
              <th className="font-medium">CPU</th>
              <th className="font-medium">Memory</th>
              <th className="font-medium">Response</th>
              <th className="font-medium">Risk score</th>
            </tr>
          </thead>
          <tbody>
            {services.map((s) => {
              const risk = riskLevel(s.risk);
              return (
                <tr key={s.container_id} className="border-t border-edge">
                  <td className="py-2.5">
                    <div>{s.name}</div>
                    <div className="text-xs text-mute">{s.container_id}</div>
                  </td>
                  <td>
                    <span className={`flex items-center gap-2 capitalize ${statusColor[s.status]}`}>
                      <span className={`h-2 w-2 rounded-full ${statusDot[s.status]}`} />
                      {s.status}
                    </span>
                  </td>
                  <td>{s.cpu}%</td>
                  <td>{s.memory}%</td>
                  <td>{s.response_ms} ms</td>
                  <td className={risk.color}>{s.risk} · {risk.label}</td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
    </section>
  );
}
