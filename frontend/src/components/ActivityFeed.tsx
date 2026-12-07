import { useQuery } from "@tanstack/react-query";
import { poll } from "../services/live";
import { api } from "../services/api";
import { clock } from "../utils/status";

const dot: Record<string, string> = { incident_created: "bg-crit", incident_resolved: "bg-ok", healing_action: "bg-blue" };

export default function ActivityFeed() {
  const { data, isLoading, isError } = useQuery({ queryKey: ["activity"], queryFn: api.activity, refetchInterval: poll(5_000) });
  return (
    <section className="rounded-xl border border-edge bg-panel p-5">
      <h2 className="font-semibold">Live activity</h2>
      {isLoading && <p className="mt-3 text-sm text-mute">Loading…</p>}
      {isError && <p role="alert" className="mt-3 text-sm text-crit">Could not load activity.</p>}
      {data && data.length === 0 && <p className="mt-3 text-sm text-mute">No incidents or recovery actions yet.</p>}
      <ul className="mt-3 max-h-80 space-y-3 overflow-y-auto pr-1">
        {(data ?? []).map((a) => (
          <li key={a.id} className="flex gap-3 text-sm">
            <span className={`mt-1.5 h-2 w-2 shrink-0 rounded-full ${dot[a.type] ?? "bg-mute"}`} />
            <div className="min-w-0">
              <div>{a.title}</div>
              <div className="truncate text-xs text-mute" title={a.detail}>{a.service} · {clock(a.time)}{a.detail ? ` · ${a.detail}` : ""}</div>
            </div>
          </li>
        ))}
      </ul>
    </section>
  );
}
