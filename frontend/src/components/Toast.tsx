import { createContext, useCallback, useContext, useState, type ReactNode } from "react";
import { X } from "lucide-react";

type Tone = "info" | "good" | "bad" | "warn";
interface ToastInput { title: string; detail?: string; tone?: Tone }
interface ToastItem extends ToastInput { id: number }

const Ctx = createContext<{ push: (t: ToastInput) => void }>({ push: () => undefined });
export const useToast = () => useContext(Ctx);

const border: Record<Tone, string> = { info: "border-blue/50", good: "border-ok/50", bad: "border-crit/50", warn: "border-warn/50" };
let next = 1;

export function ToastProvider({ children }: { children: ReactNode }) {
  const [items, setItems] = useState<ToastItem[]>([]);
  const dismiss = useCallback((id: number) => setItems((xs) => xs.filter((x) => x.id !== id)), []);
  const push = useCallback((t: ToastInput) => {
    const id = next++;
    setItems((xs) => [...xs.slice(-3), { ...t, id }]);
    setTimeout(() => dismiss(id), 7000);
  }, [dismiss]);

  return (
    <Ctx.Provider value={{ push }}>
      {children}
      <div className="pointer-events-none fixed bottom-4 right-4 z-40 flex w-80 max-w-[calc(100vw-2rem)] flex-col gap-2" role="status" aria-live="polite">
        {items.map((t) => (
          <div key={t.id} className={`pointer-events-auto rounded-xl border ${border[t.tone ?? "info"]} bg-panel p-3 text-sm shadow-lg`}>
            <div className="flex items-start justify-between gap-2">
              <div className="font-medium">{t.title}</div>
              <button onClick={() => dismiss(t.id)} aria-label="Dismiss" className="text-mute hover:text-ink"><X size={14} /></button>
            </div>
            {t.detail && <p className="mt-1 text-mute">{t.detail}</p>}
          </div>
        ))}
      </div>
    </Ctx.Provider>
  );
}
