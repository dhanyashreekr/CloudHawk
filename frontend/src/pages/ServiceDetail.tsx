import { useState } from "react";
import { poll } from "../services/live";
import { useQuery } from "@tanstack/react-query";
import { Link, useParams } from "react-router-dom";
import { ArrowLeft } from "lucide-react";
import { api } from "../services/api";
import StatCard from "../components/StatCard";
import TrendChart from "../charts/TrendChart";
import SimulationPanel from "../components/SimulationPanel";
import { Cpu, Gauge, MemoryStick, Network } from "lucide-react";
import { statusColor, timeAgo } from "../utils/status";

const RANGES = [{ label: "15 min", m: 15 }, { label: "1 hour", m: 60 }, { label: "6 hours", m: 360 }];

export default function ServiceDetail() {
  const id = Number(useParams().serviceId);
  const [minutes, setMinutes] = useState(60);
  const svc = useQuery({ queryKey: ["service", id], queryFn: () => api.service(id), refetchInterval: poll(10_000) });
  const hist = useQuery({ queryKey: ["history", id, minutes], queryFn: () => api.history(id, minutes), refetchInterval: poll(10_000) });

  if (svc.isLoading) return <p className="text-mute">Loading…</p>;
  if (svc.isError || !svc.data) {
    return <p className="text-crit">Service not found. <Link className="underline" to="/infrastructure">Back to services</Link></p>;
  }
  const s = svc.data;
  const m = s.latest_metric;
  const series = (hist.data ?? []).map((p) => ({
    time: new Date(p.timestamp).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" }),
    cpu: p.cpu_usage, memory: p.memory_usage, response: p.response_time ?? 0,
    net_in: p.network_in, net_out: p.network_out,
  }));

  return (
    <div className="space-y-5">
      <Link to="/infrastructure" className="inline-flex items-center gap-1.5 text-sm text-mute hover:text-ink">
        <ArrowLeft size={14} aria-hidden /> All services
      </Link>
      <div>
        <h2 className="text-xl font-semibold">{s.service_name}</h2>
        <p className="text-sm text-mute">
          {s.container_id ?? "no container id"} · {s.service_type} ·{" "}
          <span className={`capitalize ${statusColor[s.status]}`}>{s.status}</span> · last check {timeAgo(s.last_health_check)}
        </p>
      </div>
      <div className="grid grid-cols-2 gap-3 xl:grid-cols-4">
        <StatCard label="CPU" value={m ? `${m.cpu_usage}%` : "–"} icon={Cpu} />
        <StatCard label="Memory" value={m ? `${m.memory_usage}%` : "–"} icon={MemoryStick} tone="text-violet" />
        <StatCard label="Network in / out" value={m ? `${m.network_in} / ${m.network_out}` : "–"} icon={Network} tone="text-ok" />
        <StatCard label="Response time" value={m?.response_time != null ? `${m.response_time} ms` : "–"} icon={Gauge} tone="text-warn" />
      </div>
      {s.meta?.managed === true && <SimulationPanel serviceId={s.id} name={s.service_name} />}
      <div className="flex gap-2" role="group" aria-label="Time range">
        {RANGES.map((r) => (
          <button key={r.m} onClick={() => setMinutes(r.m)} aria-pressed={minutes === r.m}
            className={`rounded-lg border px-3 py-1 text-sm ${minutes === r.m ? "border-blue bg-panel text-ink" : "border-edge text-mute hover:text-ink"}`}>
            {r.label}
          </button>
        ))}
      </div>
      {series.length === 0 ? (
        <p className="rounded-xl border border-dashed border-edge bg-panel p-6 text-sm text-mute">No metrics in this time range.</p>
      ) : (
        <div className="grid gap-5 lg:grid-cols-2">
          <TrendChart title="CPU and memory" data={series} unit="%" lines={[
            { key: "cpu", label: "CPU", color: "#5B8CFF" }, { key: "memory", label: "Memory", color: "#8B7BFF" }]} />
          <TrendChart title="Response time" data={series} unit="" lines={[{ key: "response", label: "ms", color: "#34D399" }]} />
          <TrendChart title="Network (KB/s)" data={series} unit="" lines={[
            { key: "net_in", label: "In", color: "#5B8CFF" }, { key: "net_out", label: "Out", color: "#FBBF24" }]} />
        </div>
      )}
    </div>
  );
}
