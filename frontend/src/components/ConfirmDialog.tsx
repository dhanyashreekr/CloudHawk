import { useEffect, useRef } from "react";

interface Props {
  open: boolean;
  title: string;
  message: string;
  confirmLabel: string;
  onConfirm: () => void;
  onCancel: () => void;
}

export default function ConfirmDialog({ open, title, message, confirmLabel, onConfirm, onCancel }: Props) {
  const ref = useRef<HTMLButtonElement>(null);
  useEffect(() => {
    if (!open) return;
    ref.current?.focus();
    const esc = (e: KeyboardEvent) => e.key === "Escape" && onCancel();
    window.addEventListener("keydown", esc);
    return () => window.removeEventListener("keydown", esc);
  }, [open, onCancel]);
  if (!open) return null;
  return (
    <div className="fixed inset-0 z-30 grid place-items-center bg-black/60 p-4" role="dialog" aria-modal="true" aria-label={title}>
      <div className="w-full max-w-sm rounded-xl border border-edge bg-panel p-5">
        <h3 className="font-semibold">{title}</h3>
        <p className="mt-2 text-sm text-mute">{message}</p>
        <div className="mt-5 flex justify-end gap-2">
          <button onClick={onCancel} className="rounded-lg border border-edge px-3 py-1.5 text-sm text-mute hover:text-ink">Cancel</button>
          <button ref={ref} onClick={onConfirm} className="rounded-lg bg-blue px-3 py-1.5 text-sm font-medium text-bg">{confirmLabel}</button>
        </div>
      </div>
    </div>
  );
}
