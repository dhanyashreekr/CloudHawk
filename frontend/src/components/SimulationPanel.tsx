import { useState } from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { FlaskConical } from "lucide-react";
import { api } from "../services/api";
import ConfirmDialog from "./ConfirmDialog";

interface Command {
  label: string;
  hint: string;
  path: string;
  body: Record<string, unknown>;
  danger?: boolean;
}

const commands = (id: number): Command[] => [
  { label: "CPU load +50%", hint: "60 s", path: "cpu-load", body: { service_id: id, level: 50, duration: 60 } },
  { label: "Memory +60 MB", hint: "60 s", path: "memory", body: { service_id: id, mb: 60, duration: 60 } },
  { label: "Latency +800 ms", hint: "60 s", path: "latency", body: { service_id: id, ms: 800, duration: 60 } },
  { label: "Gradual degradation", hint: "2 min ramp", path: "degrade", body: { service_id: id, duration: 120, end_in_failure: false } },
  { label: "Simulate failure", hint: "60 s unavailable", path: "failure", body: { service_id: id, duration: 60 }, danger: true },
  { label: "Restore normal", hint: "clears all faults", path: "recovery", body: { service_id: id } },
];

export default function SimulationPanel({ serviceId, name }: { serviceId: number; name: string }) {
  const qc = useQueryClient();
  const [pending, setPending] = useState<Command | null>(null);
  const [note, setNote] = useState<{ ok: boolean; text: string } | null>(null);

  const run = useMutation({
    mutationFn: (c: Command) => api.simulate(c.path, c.body),
    onSuccess: (_d, c) => {
      setNote({ ok: true, text: `${c.label} sent to ${name}. It appears in the metrics within one collection interval.` });
      qc.invalidateQueries({ queryKey: ["service", serviceId] });
    },
    onError: (e: Error) => setNote({ ok: false, text: e.message }),
  });

  return (
    <section className="rounded-xl border border-edge bg-panel p-5">
      <h2 className="flex items-center gap-2 font-semibold"><FlaskConical size={16} className="text-violet" aria-hidden /> Simulation controls</h2>
      <p className="mt-1 text-sm text-mute">
        Injects bounded, auto-expiring faults inside the <span className="text-ink">{name}</span> demo container only. Nothing on your computer is affected.
      </p>
      <div className="mt-4 flex flex-wrap gap-2">
        {commands(serviceId).map((c) => (
          <button key={c.label} onClick={() => setPending(c)} disabled={run.isPending}
            className={`rounded-lg border px-3 py-1.5 text-sm transition-colors disabled:opacity-50 ${c.danger ? "border-crit/50 text-crit hover:bg-crit/10" : "border-edge hover:border-blue"}`}>
            {c.label} <span className="text-xs text-mute">· {c.hint}</span>
          </button>
        ))}
      </div>
      {note && <p role="status" className={`mt-3 text-sm ${note.ok ? "text-ok" : "text-crit"}`}>{note.text}</p>}
      <ConfirmDialog
        open={pending !== null}
        title={pending?.label ?? ""}
        message={`This changes the behaviour of ${name} (${pending?.hint}). Continue?`}
        confirmLabel="Run"
        onCancel={() => setPending(null)}
        onConfirm={() => { if (pending) run.mutate(pending); setPending(null); }}
      />
    </section>
  );
}
