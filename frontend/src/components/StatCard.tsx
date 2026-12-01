import type { LucideIcon } from "lucide-react";

interface Props {
  label: string;
  value: string | number;
  icon: LucideIcon;
  tone?: string;
}

export default function StatCard({ label, value, icon: Icon, tone = "text-blue" }: Props) {
  return (
    <div className="rounded-xl border border-edge bg-panel p-4">
      <div className="flex items-center justify-between text-sm text-mute">
        {label}
        <Icon size={16} className={tone} aria-hidden />
      </div>
      <div className="mt-2 text-2xl font-semibold">{value}</div>
    </div>
  );
}
