import { useState } from "react";
import { poll } from "../services/live";
import { useQuery } from "@tanstack/react-query";
import { Search } from "lucide-react";
import { api } from "../services/api";
import Badge from "../components/Badge";

const fmt = (iso: string | null) => (iso ? new Date(iso).toLocaleString() : "–");

export default function Incidents() {
  const [status, setStatus] = useState("");
  const [severity, setSeverity] = useState("");
  const [q, setQ] = useState("");
  const [open, setOpen] = useState<number | null>(null);
  const list = useQuery({ queryKey: ["incidents", status, severity, q], queryFn: () => api.incidents({ status, severity, q }), refetchInterval: poll(8_000) });
  const detail = useQuery({ queryKey: ["incident", open], queryFn: () => api.incident(open!), enabled: open !== null });

  const sel = "rounded-lg border border-edge bg-panel px-3 py-1.5 text-sm";
  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center gap-2">
        <label className="relative">
          <span className="sr-only">Search incidents</span>
          <Search size={14} className="absolute left-3 top-2.5 text-mute" aria-hidden />
          <input value={q} onChange={(e) => setQ(e.target.value)} placeholder="Search…" maxLength={100} className={`${sel} pl-8`} />
        </label>
        <select aria-label="Status" value={status} onChange={(e) => setStatus(e.target.value)} className={sel}>
          <option value="">All statuses</option><option value="OPEN">Open</option><option value="INVESTIGATING">Investigating</option><option value="RESOLVED">Resolved</option>
        </select>
        <select aria-label="Severity" value={severity} onChange={(e) => setSeverity(e.target.value)} className={sel}>
          <option value="">All severities</option>
          {["CRITICAL", "HIGH", "MEDIUM", "LOW", "INFO"].map((s) => <option key={s} value={s}>{s[0] + s.slice(1).toLowerCase()}</option>)}
        </select>
      </div>

      {list.isLoading && <p className="text-mute">Loading incidents…</p>}
      {list.isError && <p role="alert" className="text-crit">Could not load incidents.</p>}
      {list.data && list.data.length === 0 && (
        <p className="rounded-xl border border-dashed border-edge bg-panel p-8 text-center text-sm text-mute">
          No incidents{status || severity || q ? " match these filters" : " yet. Try the simulation on a service page"}.
        </p>
      )}
      {list.data && list.data.length > 0 && (
        <section className="overflow-x-auto rounded-xl border border-edge bg-panel p-5">
          <table className="w-full min-w-[760px] text-left text-sm">
            <thead className="text-mute"><tr>
              {["ID", "Service", "Type", "Severity", "Status", "Created", "Resolved"].map((h) => <th key={h} className="py-2 pr-3 font-medium">{h}</th>)}
            </tr></thead>
            <tbody>
              {list.data.map((i) => (
                <tr key={i.id} className="cursor-pointer border-t border-edge hover:bg-bg/40" onClick={() => setOpen(open === i.id ? null : i.id)}>
                  <td className="py-2.5 pr-3">#{i.id}</td><td className="pr-3">{i.service_name}</td>
                  <td className="pr-3">{i.incident_type.replaceAll("_", " ").toLowerCase()}</td>
                  <td className="pr-3"><Badge value={i.severity} /></td><td className="pr-3"><Badge value={i.status} /></td>
                  <td className="pr-3 text-mute">{fmt(i.created_at)}</td><td className="text-mute">{fmt(i.resolved_at)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </section>
      )}

      {open !== null && detail.data && (
        <section className="rounded-xl border border-blue/40 bg-panel p-5 text-sm">
          <h2 className="font-semibold">Incident #{detail.data.id}</h2>
          <p className="mt-2">{detail.data.description}</p>
          {detail.data.resolution && <p className="mt-2 text-ok">Resolution: {detail.data.resolution}</p>}
          <h3 className="mt-4 font-medium">Recovery actions</h3>
          {detail.data.healing_actions.length === 0 ? <p className="text-mute">None recorded.</p> : (
            <ul className="mt-2 space-y-2">
              {detail.data.healing_actions.map((a) => (
                <li key={a.id} className="rounded-lg border border-edge p-3">
                  <div className="flex flex-wrap items-center gap-2"><Badge value={a.action_status} /> {a.action_type.replaceAll("_", " ")} <span className="text-mute">({a.execution_mode.toLowerCase()})</span></div>
                  {a.result && <p className="mt-1 text-mute">{a.result}</p>}
                </li>
              ))}
            </ul>
          )}
        </section>
      )}
    </div>
  );
}
