import type { ActivityItem, AnalyzeResult, AppSettings, Evaluation, HealingAction, HealingStatus, HealthResponse, Incident, IncidentDetail, Metric, ModelStatus, MonitoringStatus, Overview, Prediction, ReadyResponse, Service } from "../types/api";

const BASE = "/api/v1";

async function get<T>(path: string): Promise<T> {
  const res = await fetch(`${BASE}${path}`);
  if (!res.ok) throw new Error(`${path} failed with ${res.status}`);
  return res.json() as Promise<T>;
}

async function post<T>(path: string, body: unknown): Promise<T> {
  const res = await fetch(`${BASE}${path}`, {
    method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body),
  });
  if (!res.ok) {
    const detail = await res.json().catch(() => ({}));
    throw new Error(typeof detail.detail === "string" ? detail.detail : `${path} failed with ${res.status}`);
  }
  return res.json() as Promise<T>;
}

async function patch<T>(path: string, body: unknown): Promise<T> {
  const res = await fetch(`${BASE}${path}`, {
    method: "PATCH", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body),
  });
  if (!res.ok) {
    const detail = await res.json().catch(() => ({}));
    throw new Error(typeof detail.detail === "string" ? detail.detail : `${path} failed with ${res.status}`);
  }
  return res.json() as Promise<T>;
}

export const api = {
  incidents: (q: { status?: string; severity?: string; q?: string }) => {
    const p = new URLSearchParams();
    Object.entries(q).forEach(([k, v]) => v && p.set(k, v));
    return get<Incident[]>(`/incidents?${p.toString()}`);
  },
  incident: (id: number) => get<IncidentDetail>(`/incidents/${id}`),
  healingStatus: () => get<HealingStatus>("/healing/status"),
  healingActions: () => get<HealingAction[]>("/healing/actions?limit=50"),
  triggerAction: (service_id: number, action_type: string) =>
    post<HealingAction>("/healing/actions/trigger", { service_id, action_type, confirm: true }),
  enableAuto: () => post<HealingStatus>("/healing/enable", { confirm: true }),
  disableAuto: () => post<HealingStatus>("/healing/disable", {}),
  killSwitch: (engaged: boolean) => post<HealingStatus>("/healing/kill-switch", { engaged }),
  setSafeMode: (safe_mode: boolean) => patch<unknown>("/settings", { safe_mode }),
  resetDemo: () => post<unknown>("/simulation/reset", {}),
  predictionsLatest: () => get<Prediction[]>("/predictions/latest"),
  predictionHistory: (id: number) => get<Prediction[]>(`/predictions/${id}?limit=120`),
  modelStatus: () => get<ModelStatus>("/predictions/model-status"),
  evaluation: () => get<Evaluation>("/predictions/evaluation"),
  analyze: (service_id: number) => post<AnalyzeResult>("/predictions/analyze", { service_id }),
  monitoring: () => get<MonitoringStatus>("/monitoring/status"),
  simulate: (path: string, body: Record<string, unknown>) => post<unknown>(`/simulation/${path}`, body),
  health: () => get<HealthResponse>("/health"),
  ready: () => get<ReadyResponse>("/health/ready"),
  services: () => get<Service[]>("/services"),
  service: (id: number) => get<Service>(`/services/${id}`),
  history: (id: number, minutes: number) => get<Metric[]>(`/metrics/history?service_id=${id}&minutes=${minutes}&max_points=300`),
  overview: () => get<Overview>("/overview/summary"),
  activity: () => get<ActivityItem[]>("/overview/activity?limit=20"),
  settings: () => get<AppSettings>("/settings"),
  saveSettings: (changes: Record<string, unknown>) => patch<AppSettings>("/settings", changes),
  simulationStatus: () => get<{ targets: { service: string; reachable: boolean; limits?: { cpu: number; memory_mb: number; latency_ms: number; duration_s: number } }[] }>("/simulation/status"),
};
