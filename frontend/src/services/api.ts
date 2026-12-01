import type { DemoOverview, HealthResponse, ReadyResponse } from "../types/api";

const BASE = "/api/v1";

async function get<T>(path: string): Promise<T> {
  const res = await fetch(`${BASE}${path}`);
  if (!res.ok) throw new Error(`${path} failed with ${res.status}`);
  return res.json() as Promise<T>;
}

export const api = {
  health: () => get<HealthResponse>("/health"),
  ready: () => get<ReadyResponse>("/health/ready"),
  demoOverview: () => get<DemoOverview>("/overview/demo"),
};
