import { useEffect, useRef } from "react";
import { poll } from "../services/live";
import { useQuery } from "@tanstack/react-query";
import { api } from "../services/api";
import { useToast } from "../components/Toast";

const ORDER = ["INFO", "LOW", "MEDIUM", "HIGH", "CRITICAL"];

/** Polls the activity feed and raises a toast for each NEW event (respecting the notification settings). */
export function useNotifications() {
  const { push } = useToast();
  const settings = useQuery({ queryKey: ["settings"], queryFn: api.settings, refetchInterval: poll(30_000) });
  const activity = useQuery({ queryKey: ["activity"], queryFn: api.activity, refetchInterval: poll(5_000) });
  const seen = useRef<Set<string> | null>(null);

  useEffect(() => {
    if (!activity.data) return;
    if (seen.current === null) {                       // first load: remember what exists, do not announce it
      seen.current = new Set(activity.data.map((a) => a.id));
      return;
    }
    const enabled = settings.data?.notifications_enabled ?? true;
    const min = ORDER.indexOf(settings.data?.notify_min_severity ?? "HIGH");
    for (const a of [...activity.data].reverse()) {
      if (seen.current.has(a.id)) continue;
      seen.current.add(a.id);
      if (!enabled) continue;
      if (a.type === "incident_created" && ORDER.indexOf(a.severity) < min) continue;
      const tone = a.type === "incident_resolved" ? "good" : a.severity === "CRITICAL" || a.severity === "HIGH" ? "bad" : a.type === "healing_action" ? "info" : "warn";
      push({ title: a.title, detail: `${a.service}: ${a.detail}`.slice(0, 160), tone });
    }
  }, [activity.data, settings.data, push]);
}
