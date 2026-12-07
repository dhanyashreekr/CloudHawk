const tones: Record<string, string> = {
  CRITICAL: "border-crit/50 text-crit", HIGH: "border-crit/40 text-crit", MEDIUM: "border-warn/50 text-warn",
  LOW: "border-blue/40 text-blue", INFO: "border-edge text-mute",
  OPEN: "border-crit/40 text-crit", INVESTIGATING: "border-warn/50 text-warn", RESOLVED: "border-ok/40 text-ok",
  SUCCESS: "border-ok/40 text-ok", FAILED: "border-crit/40 text-crit", REJECTED: "border-warn/50 text-warn",
  RUNNING: "border-blue/40 text-blue", PENDING: "border-edge text-mute",
};

export default function Badge({ value }: { value: string }) {
  return <span className={`inline-block rounded-md border px-2 py-0.5 text-xs font-medium ${tones[value] ?? "border-edge text-mute"}`}>{value}</span>;
}
