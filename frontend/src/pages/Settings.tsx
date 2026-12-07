import { useEffect, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Link } from "react-router-dom";
import { api } from "../services/api";
import { useToast } from "../components/Toast";
import type { AppSettings } from "../types/api";
import { timeAgo } from "../utils/status";

type NumKey = "risk_moderate" | "risk_high" | "risk_critical" | "risk_threshold" | "observation_window" | "recovery_cooldown_seconds"
  | "max_recovery_attempts" | "action_timeout_seconds" | "collection_interval_seconds";
interface Field { key: NumKey; label: string; min: number; max: number; int: boolean; unit: string; help: string }

const FIELDS: Record<string, Field[]> = {
  "Risk thresholds": [
    { key: "risk_moderate", label: "MODERATE from", min: 1, max: 99, int: false, unit: "score", help: "Scores at or above this are MODERATE." },
    { key: "risk_high", label: "HIGH from", min: 1, max: 99, int: false, unit: "score", help: "Must be above the MODERATE cut-off." },
    { key: "risk_critical", label: "CRITICAL from", min: 1, max: 100, int: false, unit: "score", help: "Must be above the HIGH cut-off." },
  ],
  "Self-healing policy": [
    { key: "risk_threshold", label: "Risk that can trigger recovery", min: 1, max: 100, int: false, unit: "score", help: "A risk incident opens when the score stays at or above this." },
    { key: "observation_window", label: "Observation window", min: 1, max: 20, int: true, unit: "samples", help: "How many samples a condition must persist before an incident opens." },
    { key: "recovery_cooldown_seconds", label: "Recovery cooldown", min: 5, max: 3600, int: true, unit: "seconds", help: "Minimum wait between actions on the same service." },
    { key: "max_recovery_attempts", label: "Max attempts", min: 1, max: 10, int: true, unit: "per 30 min", help: "Per service." },
    { key: "action_timeout_seconds", label: "Action timeout", min: 5, max: 120, int: true, unit: "seconds", help: "Also the time allowed for health verification." },
  ],
  "Monitoring": [
    { key: "collection_interval_seconds", label: "Collection interval", min: 2, max: 300, int: true, unit: "seconds", help: "Takes effect from the next collection cycle." },
  ],
};
const ALL = Object.values(FIELDS).flat();

export default function Settings() {
  const qc = useQueryClient();
  const { push } = useToast();
  const settings = useQuery({ queryKey: ["settings"], queryFn: api.settings });
  const monitoring = useQuery({ queryKey: ["monitoring"], queryFn: api.monitoring });
  const sim = useQuery({ queryKey: ["sim-status"], queryFn: api.simulationStatus, retry: 0 });
  const [num, setNum] = useState<Record<string, string>>({});
  const [anomaly, setAnomaly] = useState("0.6");
  const [useTrained, setUseTrained] = useState(true);
  const [safe, setSafe] = useState(true);
  const [notify, setNotify] = useState(true);
  const [minSev, setMinSev] = useState("HIGH");
  const [serverError, setServerError] = useState<string | null>(null);

  const load = (s: AppSettings) => {
    setNum(Object.fromEntries(ALL.map((f) => [f.key, String(s[f.key])])));
    setUseTrained(s.anomaly_threshold === null);
    setAnomaly(String(s.anomaly_threshold ?? 0.6));
    setSafe(s.safe_mode); setNotify(s.notifications_enabled); setMinSev(s.notify_min_severity);
  };
  useEffect(() => { if (settings.data) load(settings.data); }, [settings.data]);

  const errors: Record<string, string> = {};
  for (const f of ALL) {
    const v = Number(num[f.key]);
    if (num[f.key] === undefined || num[f.key].trim() === "" || !Number.isFinite(v)) errors[f.key] = "Enter a number";
    else if (v < f.min || v > f.max) errors[f.key] = `Must be between ${f.min} and ${f.max}`;
    else if (f.int && !Number.isInteger(v)) errors[f.key] = "Must be a whole number";
  }
  if (!errors.risk_moderate && !errors.risk_high && !(Number(num.risk_moderate) < Number(num.risk_high))) errors.risk_high = "Must be above MODERATE";
  if (!errors.risk_high && !errors.risk_critical && !(Number(num.risk_high) < Number(num.risk_critical))) errors.risk_critical = "Must be above HIGH";
  if (!useTrained && !(Number(anomaly) >= 0 && Number(anomaly) <= 2 && anomaly.trim() !== "")) errors.anomaly = "Enter a value between 0 and 2";

  const save = useMutation({
    mutationFn: (changes: Record<string, unknown>) => api.saveSettings(changes),
    onSuccess: (s) => { setServerError(null); load(s); qc.invalidateQueries({ queryKey: ["settings"] }); push({ title: "Settings saved", tone: "good" }); },
    onError: (e: Error) => setServerError(e.message),
  });

  if (settings.isLoading) return <p className="text-mute">Loading settings…</p>;
  if (settings.isError || !settings.data) return <p role="alert" className="text-crit">Could not load settings.</p>;
  const cur = settings.data;

  const submit = () => {
    const changes: Record<string, unknown> = {};
    for (const f of ALL) if (Number(num[f.key]) !== cur[f.key]) changes[f.key] = Number(num[f.key]);
    const anomalyValue = useTrained ? null : Number(anomaly);
    if (anomalyValue !== cur.anomaly_threshold) changes.anomaly_threshold = anomalyValue;
    if (safe !== cur.safe_mode) changes.safe_mode = safe;
    if (notify !== cur.notifications_enabled) changes.notifications_enabled = notify;
    if (minSev !== cur.notify_min_severity) changes.notify_min_severity = minSev;
    if (Object.keys(changes).length === 0) { push({ title: "No changes to save" }); return; }
    save.mutate(changes);
  };
  const input = "w-28 rounded-lg border bg-bg px-3 py-1.5 text-sm";
  const lim = sim.data?.targets.find((t) => t.limits)?.limits;

  return (
    <form className="space-y-5" onSubmit={(e) => { e.preventDefault(); if (Object.keys(errors).length === 0) submit(); }} noValidate>
      {Object.entries(FIELDS).map(([title, fields]) => (
        <section key={title} className="rounded-xl border border-edge bg-panel p-5">
          <h2 className="font-semibold">{title}</h2>
          <div className="mt-4 grid gap-x-8 gap-y-4 md:grid-cols-2">
            {fields.map((f) => (
              <div key={f.key}>
                <label htmlFor={f.key} className="text-sm">{f.label}</label>
                <div className="mt-1 flex items-center gap-2">
                  <input id={f.key} inputMode="decimal" value={num[f.key] ?? ""} onChange={(e) => setNum({ ...num, [f.key]: e.target.value })}
                    aria-invalid={!!errors[f.key]} aria-describedby={`${f.key}-h`} className={`${input} ${errors[f.key] ? "border-crit" : "border-edge"}`} />
                  <span className="text-xs text-mute">{f.unit}</span>
                </div>
                <p id={`${f.key}-h`} className={`mt-1 text-xs ${errors[f.key] ? "text-crit" : "text-mute"}`}>{errors[f.key] ?? f.help}</p>
              </div>
            ))}
            {title === "Risk thresholds" && (
              <div>
                <span className="text-sm">Anomaly threshold</span>
                <label className="mt-1 flex items-center gap-2 text-sm text-mute"><input type="checkbox" checked={useTrained} onChange={(e) => setUseTrained(e.target.checked)} /> Use the threshold learned during training</label>
                {!useTrained && <input aria-label="Anomaly threshold" value={anomaly} onChange={(e) => setAnomaly(e.target.value)} aria-invalid={!!errors.anomaly} className={`${input} mt-2 ${errors.anomaly ? "border-crit" : "border-edge"}`} />}
                <p className={`mt-1 text-xs ${errors.anomaly ? "text-crit" : "text-mute"}`}>{errors.anomaly ?? "Lower values flag more samples as anomalies."}</p>
              </div>
            )}
          </div>
          {title === "Self-healing policy" && (
            <div className="mt-4 space-y-2 border-t border-edge pt-4 text-sm">
              <label className="flex items-center gap-2"><input type="checkbox" checked={safe} onChange={(e) => setSafe(e.target.checked)} /> Safe mode: automatic mode may only run non-disruptive actions</label>
              <p className="text-mute">Auto-healing is <b className={cur.auto_healing_enabled ? "text-warn" : "text-ok"}>{cur.auto_healing_enabled ? "enabled" : "disabled"}</b>
                {cur.kill_switch && <b className="text-crit"> (kill switch engaged)</b>}. To enable it, use the kill switch, or run manual actions, go to the <Link to="/self-healing" className="text-blue hover:underline">Self-Healing page</Link>, which asks for confirmation.</p>
            </div>
          )}
        </section>
      ))}

      <section className="rounded-xl border border-edge bg-panel p-5">
        <h2 className="font-semibold">Notifications</h2>
        <div className="mt-3 flex flex-wrap items-center gap-6 text-sm">
          <label className="flex items-center gap-2"><input type="checkbox" checked={notify} onChange={(e) => setNotify(e.target.checked)} /> Show pop-up notifications</label>
          <label className="flex items-center gap-2 text-mute">Minimum incident severity
            <select value={minSev} onChange={(e) => setMinSev(e.target.value)} disabled={!notify} className="rounded-lg border border-edge bg-bg px-2 py-1 text-ink">
              {["INFO", "LOW", "MEDIUM", "HIGH", "CRITICAL"].map((s) => <option key={s}>{s}</option>)}
            </select></label>
        </div>
      </section>

      <section className="rounded-xl border border-edge bg-panel p-5 text-sm">
        <h2 className="font-semibold">Read-only configuration</h2>
        <p className="text-xs text-mute">Set in .env or code; changing these needs a restart.</p>
        <dl className="mt-3 grid gap-x-8 gap-y-1 md:grid-cols-2">
          {([
            ["Prometheus", monitoring.data?.prometheus_url ?? "–"],
            ["Prometheus reachable", monitoring.data?.prometheus_reachable == null ? "unknown" : monitoring.data.prometheus_reachable ? "yes" : "no (using direct scrape)"],
            ["Last collection", timeAgo(monitoring.data?.last_tick ?? null)],
            ["Monitored services (allowlist)", monitoring.data?.targets.map((t) => t.name).join(", ") ?? "–"],
            ["Simulation caps", lim ? `CPU +${lim.cpu}%, memory +${lim.memory_mb} MB, latency +${lim.latency_ms} ms, max ${lim.duration_s}s` : "workload unreachable"],
            ["Scope", "Simulations only run inside the demo containers"],
          ] as [string, string][]).map(([k, v]) => <div key={k} className="flex justify-between gap-4"><dt className="text-mute">{k}</dt><dd className="text-right">{v}</dd></div>)}
        </dl>
      </section>

      {serverError && <p role="alert" className="text-sm text-crit">{serverError}</p>}
      <div className="flex items-center gap-3">
        <button type="submit" disabled={save.isPending || Object.keys(errors).length > 0} className="rounded-lg bg-blue px-4 py-2 text-sm font-medium text-bg disabled:opacity-50">{save.isPending ? "Saving…" : "Save settings"}</button>
        <button type="button" onClick={() => load(cur)} className="rounded-lg border border-edge px-4 py-2 text-sm text-mute hover:text-ink">Discard changes</button>
      </div>
    </form>
  );
}
