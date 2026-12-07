import { useQuery } from "@tanstack/react-query";
import { poll } from "../services/live";
import { Link } from "react-router-dom";
import { Activity, AlertTriangle, CheckCircle2, Server, ShieldAlert, Wrench } from "lucide-react";
import { api } from "../services/api";
import StatCard from "../components/StatCard";
import HealthPanel from "../components/HealthPanel";
import ServiceTable from "../components/ServiceTable";
import ActivityFeed from "../components/ActivityFeed";
import Badge from "../components/Badge";
import TrendChart from "../charts/TrendChart";
import RiskDistribution from "../charts/RiskDistribution";
import { clock, riskLevel } from "../utils/status";

export default function Overview() {
  const { data, isLoading, isError, refetch } = useQuery({ queryKey: ["overview"], queryFn: api.overview, refetchInterval: poll(10_000) });

  if (isLoading) return <p className="text-mute">Loading overview…</p>;
  if (isError || !data) {
    return (
      <div className="rounded-xl border border-crit/40 bg-panel p-5">
        <p className="font-medium text-crit">Cannot reach the CloudHawk API.</p>
        <p className="mt-1 text-sm text-mute">Start the backend (docker compose up --build) and try again.</p>
        <button onClick={() => refetch()} className="mt-3 rounded-lg bg-blue px-3 py-1.5 text-sm font-medium text-bg">Retry</button>
      </div>
    );
  }
  const { summary: s, services, series: raw, system } = data;
  const series = raw.map((p) => ({ ...p, time: clock(p.time) }));

  if (s.total_services === 0) {
    return (
      <p className="rounded-xl border border-dashed border-edge bg-panel p-8 text-center text-sm text-mute">
        No services are being monitored yet. The collector registers the demo containers when the backend starts. Check that ENABLE_COLLECTOR is true and look at the backend logs.
      </p>
    );
  }

  return (
    <div className="space-y-5">
      {!system.collector_enabled && (
        <div className="flex items-start gap-2 rounded-xl border border-warn/40 bg-warn/10 px-4 py-3 text-sm text-warn">
          <AlertTriangle size={16} className="mt-0.5 shrink-0" aria-hidden /> The collector is disabled, so the numbers below will not update.
        </div>
      )}
      <div className="grid grid-cols-2 gap-3 md:grid-cols-3 xl:grid-cols-6">
        <StatCard label="Services" value={s.total_services} icon={Server} hint={s.unknown ? `${s.unknown} unknown` : undefined} />
        <StatCard label="Healthy" value={s.healthy} icon={CheckCircle2} tone="text-ok" />
        <StatCard label="Warning" value={s.warning} icon={AlertTriangle} tone="text-warn" />
        <StatCard label="Critical" value={s.critical} icon={ShieldAlert} tone="text-crit" />
        <StatCard label="Active incidents" value={s.active_incidents} icon={Activity} tone="text-violet" />
        <StatCard label="Recovery actions" value={s.recovery_actions} icon={Wrench} tone="text-violet" hint={s.recovery_actions ? `${s.recovery_success} succeeded, ${s.recovery_failed} failed` : undefined} />
      </div>

      <div className="grid gap-5 lg:grid-cols-3">
        <HealthPanel score={s.health_score} system={system} />
        <section className="rounded-xl border border-edge bg-panel p-5">
          <h2 className="font-semibold">Failure-risk overview</h2>
          <p className="text-xs text-mute">Model estimates, not guarantees</p>
          <ul className="mt-3 space-y-3">
            {services.map((sv) => {
              const lvl = sv.risk_score == null ? null : riskLevel(sv.risk_score);
              return (
                <li key={sv.id}>
                  <div className="flex justify-between text-sm"><Link to="/predictions" className="hover:text-blue">{sv.name}</Link>
                    <span className={lvl?.color ?? "text-mute"}>{lvl ? `${sv.risk_score!.toFixed(0)} · ${lvl.label}` : "collecting…"}{sv.anomaly_detected ? " · anomaly" : ""}</span></div>
                  <div className="mt-1 h-1.5 rounded-full bg-edge" role="presentation">
                    <div className={`h-1.5 rounded-full ${sv.risk_score != null && sv.risk_score >= 60 ? "bg-crit" : sv.risk_score != null && sv.risk_score >= 30 ? "bg-warn" : "bg-ok"}`} style={{ width: `${sv.risk_score ?? 0}%` }} />
                  </div>
                </li>
              );
            })}
          </ul>
        </section>
        <RiskDistribution data={data.risk_distribution} />
      </div>

      {series.length > 1 ? (
        <div className="grid gap-5 lg:grid-cols-3">
          <TrendChart title="CPU and memory (avg)" data={series} unit="%" lines={[{ key: "cpu", label: "CPU", color: "#5B8CFF" }, { key: "memory", label: "Memory", color: "#8B7BFF" }]} />
          <TrendChart title="Response time (avg ms)" data={series} unit="" lines={[{ key: "response_ms", label: "ms", color: "#34D399" }]} />
          <TrendChart title="Network (KB/s)" data={series} unit="" lines={[{ key: "net_in", label: "In", color: "#5B8CFF" }, { key: "net_out", label: "Out", color: "#FBBF24" }]} />
        </div>
      ) : <p className="rounded-xl border border-dashed border-edge bg-panel p-6 text-sm text-mute">Charts appear once a couple of minutes of metrics have been collected.</p>}

      <div className="grid gap-5 lg:grid-cols-3">
        <div className="lg:col-span-2"><ServiceTable services={services} /></div>
        <ActivityFeed />
      </div>

      <section className="rounded-xl border border-edge bg-panel p-5">
        <div className="flex items-center justify-between"><h2 className="font-semibold">Recent incidents</h2><Link to="/incidents" className="text-sm text-blue hover:underline">View all</Link></div>
        {data.recent_incidents.length === 0 ? <p className="mt-3 text-sm text-mute">No incidents recorded.</p> : (
          <ul className="mt-3 divide-y divide-edge">
            {data.recent_incidents.map((i) => (
              <li key={i.id} className="flex flex-wrap items-center gap-3 py-2 text-sm">
                <span className="text-mute">#{i.id}</span><Badge value={i.severity} /><Badge value={i.status} />
                <span>{i.service_name}</span><span className="text-mute">{i.incident_type.replaceAll("_", " ").toLowerCase()}</span>
              </li>
            ))}
          </ul>
        )}
      </section>
    </div>
  );
}
