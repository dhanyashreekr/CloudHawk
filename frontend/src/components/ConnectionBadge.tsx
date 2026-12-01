import { useBackendStatus, type BackendState } from "../hooks/useBackendStatus";

const copy: Record<BackendState, { label: string; dot: string }> = {
  checking: { label: "Checking API", dot: "bg-mute" },
  connected: { label: "API connected", dot: "bg-ok" },
  degraded: { label: "API up, database down", dot: "bg-warn" },
  offline: { label: "API unreachable", dot: "bg-crit" },
};

export default function ConnectionBadge() {
  const { state, version } = useBackendStatus();
  const c = copy[state];
  return (
    <div
      role="status"
      className="flex items-center gap-2 rounded-lg border border-edge bg-panel px-3 py-1.5 text-sm"
    >
      <span className={`h-2 w-2 rounded-full ${c.dot}`} />
      <span>{c.label}</span>
      {version && <span className="text-mute">v{version}</span>}
    </div>
  );
}
