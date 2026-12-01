import { Hammer } from "lucide-react";

export default function ComingSoon({ title, milestone }: { title: string; milestone: string }) {
  return (
    <div className="flex flex-col items-center rounded-xl border border-dashed border-edge bg-panel px-6 py-16 text-center">
      <Hammer className="text-violet" aria-hidden />
      <h2 className="mt-3 text-lg font-semibold">{title}</h2>
      <p className="mt-1 max-w-sm text-sm text-mute">This page is built in {milestone}.</p>
    </div>
  );
}
