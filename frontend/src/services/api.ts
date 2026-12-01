import type { DemoOverview, HealthResponse, Metric, ReadyResponse, Service } from "../types/api";

const BASE = "/api/v1";

async function get<T>(path: string): Promise<T> {
  const res = await fetch(`${BASE}${path}`);
  if (!res.ok) throw new Error(`${path} failed with ${res.status}`);
  return res.json() as Promise<T>;
}

export const api = {
  health: () => get<HealthResponse>("/health"),
  ready: () => get<ReadyResponse>("/health/ready"),
  services: () => get<Service[]>("/services"),
  service: (id: number) => get<Service>(`/services/${id}`),
  history: (id: number, minutes: number) => get<Metric[]>(`/metrics/history?service_id=${id}&minutes=${minutes}`),
  demoOverview: () => get<DemoOverview>("/overview/demo"),
};
