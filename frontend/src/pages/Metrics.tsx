import { useState } from "react";
import { poll } from "../services/live";
import { useQuery } from "@tanstack/react-query";
import { api } from "../services/api";
import TrendChart from "../charts/TrendChart";
import { clock } from "../utils/status";

const RANGES = [{ label: "15 min", m: 15 }, { label: "1 hour", m: 60 }, { label: "6 hours", m: 360 }, { label: "24 hours", m: 1440 }];

export default function Metrics() {
  const services = useQuery({ queryKey: ["services"], queryFn: api.services });
  const [picked, setPicked] = useState<number | null>(null);
  const [minutes, setMinutes] = useState(60);
  const [live, setLive] = useState(true);
  const id = picked ?? services.data?.[0]?.id ?? null;
  const hist = useQuery({ queryKey: ["history", id, minutes], queryFn: () => api.history(id!, minutes), enabled: id !== null, refetchInterval: live ? poll(10_000) : false, meta: { paused: !live } });

  if (services.isLoading) return <p className="text-mute">Loading…</p>;
  if (!services.data?.length) return <p className="rounded-xl border border-dashed border-edge bg-panel p-8 text-center text-sm text-mute">No services yet.</p>;

  const rows = hist.data ?? [];
  const data = rows.map((m) => ({ time: clock(m.timestamp), cpu: +m.cpu_usage.toFixed(1), memory: +m.memory_usage.toFixed(1), net_in: +m.network_in.toFixed(1), net_out: +m.network_out.toFixed(1), rt: +(m.response_time ?? 0).toFixed(0), err: +m.error_rate.toFixed(2) }));
  const sel = "rounded-lg border border-edge bg-panel px-3 py-1.5 text-sm";
  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center gap-3">
        <select aria-label="Service" value={id ?? ""} onChange={(e) => setPicked(Number(e.target.value))} className={sel}>
          {services.data.map((s) => <option key={s.id} value={s.id}>{s.service_name}</option>)}
        </select>
        <div className="flex gap-2" role="group" aria-label="Time range">
          {RANGES.map((r) => (
            <button key={r.m} onClick={() => setMinutes(r.m)} aria-pressed={minutes === r.m}
              className={`rounded-lg border px-3 py-1.5 text-sm ${minutes === r.m ? "border-blue bg-panel" : "border-edge text-mute hover:text-ink"}`}>{r.label}</button>
          ))}
        </div>
        <label className="flex items-center gap-2 text-sm text-mute"><input type="checkbox" checked={live} onChange={(e) => setLive(e.target.checked)} /> Live updates (10 s)</label>
      </div>

      {hist.isLoading && <p className="text-mute">Loading metrics…</p>}
      {hist.isError && <p role="alert" className="text-crit">Could not load metrics.</p>}
      {hist.data && data.length === 0 && <p className="rounded-xl border border-dashed border-edge bg-panel p-6 text-sm text-mute">No metrics in this time range.</p>}
      {data.length > 0 && (
        <>
          <div className="grid gap-5 lg:grid-cols-2">
            <TrendChart title="CPU trend" data={data} unit="%" lines={[{ key: "cpu", label: "CPU", color: "#5B8CFF" }]} />
            <TrendChart title="Memory trend" data={data} unit="%" lines={[{ key: "memory", label: "Memory", color: "#8B7BFF" }]} />
            <TrendChart title="Network (KB/s)" data={data} unit="" lines={[{ key: "net_in", label: "In", color: "#5B8CFF" }, { key: "net_out", label: "Out", color: "#FBBF24" }]} />
            <TrendChart title="Response time (ms)" data={data} unit="" lines={[{ key: "rt", label: "ms", color: "#34D399" }]} />
          </div>
          <section className="overflow-x-auto rounded-xl border border-edge bg-panel p-5">
            <h2 className="font-semibold">Metric history</h2>
            <p className="text-xs text-mute">Newest first. Long ranges are averaged into at most 300 points.</p>
            <table className="mt-3 w-full min-w-[560px] text-left text-sm">
              <thead className="text-mute"><tr>{["Time", "CPU %", "Memory %", "Net in", "Net out", "Response ms", "Errors %"].map((h) => <th key={h} className="py-2 pr-3 font-medium">{h}</th>)}</tr></thead>
              <tbody>
                {[...data].reverse().slice(0, 15).map((r, i) => (
                  <tr key={i} className="border-t border-edge"><td className="py-2 pr-3">{r.time}</td><td className="pr-3">{r.cpu}</td><td className="pr-3">{r.memory}</td><td className="pr-3">{r.net_in}</td><td className="pr-3">{r.net_out}</td><td className="pr-3">{r.rt}</td><td>{r.err}</td></tr>
                ))}
              </tbody>
            </table>
          </section>
        </>
      )}
    </div>
  );
}
