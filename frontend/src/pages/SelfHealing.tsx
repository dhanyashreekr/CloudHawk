import { useState } from "react";
import { poll } from "../services/live";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { OctagonX, ShieldCheck } from "lucide-react";
import { api } from "../services/api";
import Badge from "../components/Badge";
import ConfirmDialog from "../components/ConfirmDialog";

interface Pending { title: string; message: string; label: string; run: () => Promise<unknown> }

export default function SelfHealing() {
  const qc = useQueryClient();
  const status = useQuery({ queryKey: ["healing-status"], queryFn: api.healingStatus, refetchInterval: poll(5_000) });
  const actions = useQuery({ queryKey: ["healing-actions"], queryFn: api.healingActions, refetchInterval: poll(5_000) });
  const services = useQuery({ queryKey: ["services"], queryFn: api.services });
  const [pending, setPending] = useState<Pending | null>(null);
  const [svcId, setSvcId] = useState<number | "">("");
  const [action, setAction] = useState("reduce_load");
  const [note, setNote] = useState<{ ok: boolean; text: string } | null>(null);

  const run = useMutation({
    mutationFn: (p: Pending) => p.run(),
    onSuccess: () => { setNote({ ok: true, text: "Done." }); qc.invalidateQueries({ queryKey: ["healing-status"] }); qc.invalidateQueries({ queryKey: ["healing-actions"] }); qc.invalidateQueries({ queryKey: ["incidents"] }); },
    onError: (e: Error) => setNote({ ok: false, text: e.message }),
  });

  if (status.isLoading) return <p className="text-mute">Loading…</p>;
  if (status.isError || !status.data) return <p role="alert" className="text-crit">Could not load self-healing status.</p>;
  const s = status.data;
  const allowed = (services.data ?? []).filter((x) => s.allowed_services.includes(x.service_name));
  const chosen = svcId === "" ? allowed[0]?.id : svcId;
  const info = s.allowed_actions.find((a) => a.action === action);
  const btn = "rounded-lg border px-3 py-1.5 text-sm disabled:opacity-50";

  return (
    <div className="space-y-5">
      <section className="rounded-xl border border-edge bg-panel p-5">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h2 className="flex items-center gap-2 font-semibold"><ShieldCheck size={16} className="text-blue" aria-hidden /> Self-healing status</h2>
            <p className="mt-1 text-sm">Mode: <b className={s.kill_switch ? "text-crit" : s.auto_healing_enabled ? "text-warn" : "text-ok"}>{s.mode}</b>
              <span className="text-mute"> · safe mode {s.safe_mode ? "on (restarts need approval)" : "off"} · cooldown {s.recovery_cooldown_seconds}s · max {s.max_recovery_attempts} attempts / 30 min</span></p>
          </div>
          <div className="flex flex-wrap gap-2">
            {s.auto_healing_enabled ? (
              <button className={`${btn} border-edge hover:border-blue`} onClick={() => run.mutate({ title: "", message: "", label: "", run: api.disableAuto })}>Disable auto-healing</button>
            ) : (
              <button disabled={s.kill_switch} className={`${btn} border-warn/50 text-warn hover:bg-warn/10`}
                onClick={() => setPending({ title: "Enable auto-healing?", label: "Enable", run: api.enableAuto,
                  message: "CloudHawk will run recovery actions on the demo services by itself when an incident persists. Disruptive actions still need approval while safe mode is on." })}>
                Enable auto-healing
              </button>
            )}
            <button className={`${btn} ${s.safe_mode ? "border-edge" : "border-warn/50 text-warn"}`}
              onClick={() => setPending({ title: s.safe_mode ? "Turn safe mode off?" : "Turn safe mode on?", label: "Confirm", run: () => api.setSafeMode(!s.safe_mode),
                message: s.safe_mode ? "Automatic mode will be allowed to restart the demo services." : "Automatic mode will only run non-disruptive actions." })}>
              Safe mode: {s.safe_mode ? "on" : "off"}
            </button>
            <button className={`${btn} ${s.kill_switch ? "border-ok/50 text-ok" : "border-crit/50 text-crit hover:bg-crit/10"} inline-flex items-center gap-1.5`}
              onClick={() => run.mutate({ title: "", message: "", label: "", run: () => api.killSwitch(!s.kill_switch) })}>
              <OctagonX size={14} aria-hidden /> {s.kill_switch ? "Release kill switch" : "Kill switch"}
            </button>
          </div>
        </div>
        {s.in_flight.length > 0 && <p className="mt-3 text-sm text-blue">Running now: {s.in_flight.map((a) => `${a.action_type} on ${a.service}`).join(", ")}</p>}
        {note && <p role="status" className={`mt-3 text-sm ${note.ok ? "text-ok" : "text-crit"}`}>{note.text}</p>}
      </section>

      <section className="rounded-xl border border-edge bg-panel p-5">
        <h2 className="font-semibold">Run a recovery action</h2>
        <p className="text-sm text-mute">Only the demo services and the actions listed here can be targeted. Each run needs confirmation.</p>
        <div className="mt-3 flex flex-wrap items-end gap-3">
          <label className="text-sm"><span className="mb-1 block text-mute">Service</span>
            <select value={chosen ?? ""} onChange={(e) => setSvcId(Number(e.target.value))} className="rounded-lg border border-edge bg-bg px-3 py-1.5">
              {allowed.map((x) => <option key={x.id} value={x.id}>{x.service_name}</option>)}
            </select></label>
          <label className="text-sm"><span className="mb-1 block text-mute">Action</span>
            <select value={action} onChange={(e) => setAction(e.target.value)} className="rounded-lg border border-edge bg-bg px-3 py-1.5">
              {s.allowed_actions.map((a) => <option key={a.action} value={a.action}>{a.action.replaceAll("_", " ")}{a.disruptive ? " (disruptive)" : ""}</option>)}
            </select></label>
          <button disabled={!chosen || run.isPending} className={`${btn} border-blue bg-blue/10`}
            onClick={() => setPending({ title: `Run ${action.replaceAll("_", " ")}?`, label: "Run action",
              message: `${info?.description ?? ""}. This runs on ${allowed.find((x) => x.id === chosen)?.service_name}.`, run: () => api.triggerAction(chosen!, action) })}>
            Run action
          </button>
          <button className={`${btn} border-edge text-mute hover:text-ink`}
            onClick={() => setPending({ title: "Reset the demo?", label: "Reset", run: api.resetDemo,
              message: "Clears every injected fault on the demo services and closes open incidents. History is kept." })}>
            Reset demo
          </button>
        </div>
      </section>

      <section className="overflow-x-auto rounded-xl border border-edge bg-panel p-5">
        <h2 className="font-semibold">Action history</h2>
        {actions.data && actions.data.length === 0 ? <p className="mt-3 text-sm text-mute">No recovery actions yet.</p> : (
          <table className="mt-3 w-full min-w-[820px] text-left text-sm">
            <thead className="text-mute"><tr>{["ID", "Service", "Action", "Mode", "Status", "Duration", "Started", "Result"].map((h) => <th key={h} className="py-2 pr-3 font-medium">{h}</th>)}</tr></thead>
            <tbody>
              {(actions.data ?? []).map((a) => (
                <tr key={a.id} className="border-t border-edge align-top">
                  <td className="py-2.5 pr-3">#{a.id}</td><td className="pr-3">{a.service_name}</td><td className="pr-3">{a.action_type.replaceAll("_", " ")}</td>
                  <td className="pr-3 text-mute">{a.execution_mode.toLowerCase()}</td><td className="pr-3"><Badge value={a.action_status} /></td>
                  <td className="pr-3 text-mute">{a.duration_seconds != null ? `${a.duration_seconds}s` : "–"}</td>
                  <td className="pr-3 text-mute">{new Date(a.started_at).toLocaleTimeString()}</td><td className="text-mute">{a.result ?? a.reason}</td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </section>

      <ConfirmDialog open={pending !== null} title={pending?.title ?? ""} message={pending?.message ?? ""} confirmLabel={pending?.label ?? "Confirm"}
        onCancel={() => setPending(null)} onConfirm={() => { if (pending) run.mutate(pending); setPending(null); }} />
    </div>
  );
}
