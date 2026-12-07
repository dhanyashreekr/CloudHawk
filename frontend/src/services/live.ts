/**
 * Live updates over WebSocket (Milestone 7).
 *
 * The socket only tells the dashboard WHAT changed; the data still comes from the REST API. So when an
 * event arrives we invalidate the matching react-query caches and the visible pages refetch at once.
 *
 * - Reconnects automatically with exponential backoff (1 s -> 30 s, with jitter).
 * - While connected, pages fall back to a slow safety poll; while disconnected they poll as in M6.
 * - After every (re)connect all data is refetched, so nothing missed during an outage is lost.
 */
import { useSyncExternalStore } from "react";
import type { QueryClient } from "@tanstack/react-query";

export type LiveStatus = "connecting" | "live" | "reconnecting" | "offline";

export interface LiveEvent { seq: number; ts: string; type: string; data: Record<string, unknown> }

const SAFETY_POLL_MS = 60_000;            // slow backstop while the socket is healthy
const BACKOFF_MIN_MS = 1_000;
const BACKOFF_MAX_MS = 30_000;
const SILENCE_MS = 70_000;                // server pings every 25 s; 70 s of nothing means a dead link
const FLUSH_MS = 250;                     // coalesce bursts of events into one refetch

const KEYS: Record<string, string[]> = {
  tick: ["overview", "services", "service", "history", "pred-latest", "pred-history", "monitoring"],
  incident_created: ["incidents", "activity", "overview"],
  incident_resolved: ["incidents", "activity", "overview"],
  healing_action: ["healing-actions", "healing-status", "activity", "overview"],
  healing_status: ["healing-status", "settings", "overview"],
  settings_updated: ["settings", "healing-status", "overview", "pred-latest"],
};

let status: LiveStatus = "connecting";
let lastEvent: LiveEvent | null = null;
const listeners = new Set<() => void>();
const eventListeners = new Set<(e: LiveEvent) => void>();

function setStatus(s: LiveStatus) {
  if (s === status) return;
  status = s;
  listeners.forEach((l) => l());
}

export const isLive = () => status === "live";
/** refetchInterval for react-query: the M6 polling rate normally, a slow safety poll while the socket is live. */
export const poll = (ms: number) => () => (isLive() ? Math.max(ms, SAFETY_POLL_MS) : ms);

export function useLiveStatus(): LiveStatus {
  return useSyncExternalStore((cb) => { listeners.add(cb); return () => listeners.delete(cb); }, () => status);
}

export function onLiveEvent(fn: (e: LiveEvent) => void): () => void {
  eventListeners.add(fn);
  return () => eventListeners.delete(fn);
}

export const lastLiveEvent = () => lastEvent;

function socketUrl(): string {
  const proto = window.location.protocol === "https:" ? "wss" : "ws";
  return `${proto}://${window.location.host}/api/v1/ws`;
}

/** Start the connection. Returns a stop function. Safe to call twice (React StrictMode). */
export function startLive(queryClient: QueryClient): () => void {
  let ws: WebSocket | null = null;
  let stopped = false;
  let attempt = 0;
  let retryTimer: ReturnType<typeof setTimeout> | undefined;
  let silenceTimer: ReturnType<typeof setTimeout> | undefined;
  let flushTimer: ReturnType<typeof setTimeout> | undefined;
  const pending = new Set<string>();
  let everConnected = false;

  const flush = () => {
    flushTimer = undefined;
    pending.forEach((k) => queryClient.invalidateQueries({ queryKey: [k], predicate: (q) => !q.meta?.paused }));
    pending.clear();
  };
  const queue = (keys: string[]) => {
    keys.forEach((k) => pending.add(k));
    if (flushTimer === undefined) flushTimer = setTimeout(flush, FLUSH_MS);
  };

  const armSilence = () => {
    clearTimeout(silenceTimer);
    silenceTimer = setTimeout(() => ws?.close(), SILENCE_MS);   // triggers onclose -> reconnect
  };

  const connect = () => {
    if (stopped) return;
    setStatus(everConnected ? "reconnecting" : "connecting");
    try {
      ws = new WebSocket(socketUrl());
    } catch {
      scheduleRetry();
      return;
    }
    ws.onopen = () => {
      attempt = 0;
      armSilence();
    };
    ws.onmessage = (msg) => {
      armSilence();
      let ev: LiveEvent;
      try { ev = JSON.parse(msg.data as string) as LiveEvent; } catch { return; }
      if (ev.type === "hello") {
        setStatus("live");
        if (everConnected) queue(Object.values(KEYS).flat());   // catch up on anything missed while offline
        everConnected = true;
        return;
      }
      if (ev.type === "ping" || ev.type === "pong") return;
      lastEvent = ev;
      eventListeners.forEach((fn) => fn(ev));
      queue(KEYS[ev.type] ?? []);
    };
    ws.onclose = () => {
      clearTimeout(silenceTimer);
      ws = null;
      if (!stopped) scheduleRetry();
    };
    ws.onerror = () => ws?.close();
  };

  const scheduleRetry = () => {
    if (stopped) return;
    setStatus(everConnected ? "reconnecting" : "offline");
    const base = Math.min(BACKOFF_MAX_MS, BACKOFF_MIN_MS * 2 ** attempt);
    attempt += 1;
    retryTimer = setTimeout(connect, base / 2 + Math.random() * (base / 2));
  };

  connect();
  return () => {
    stopped = true;
    clearTimeout(retryTimer); clearTimeout(silenceTimer); clearTimeout(flushTimer);
    if (ws) { ws.onclose = null; ws.close(); }
    setStatus("connecting");
  };
}
