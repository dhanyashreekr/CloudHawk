export type ServiceStatus = "healthy" | "warning" | "critical" | "unknown";

export interface HealthResponse {
  status: string;
  service: string;
  version: string;
  environment: string;
  timestamp: string;
}

export interface ReadyResponse {
  status: string;
  database: string;
}

export interface DemoService {
  name: string;
  container_id: string;
  status: ServiceStatus;
  cpu: number;
  memory: number;
  response_ms: number;
  risk: number;
}

export interface DemoOverview {
  data_source: string;
  notice: string;
  summary: {
    total_services: number;
    healthy: number;
    warning: number;
    critical: number;
    active_incidents: number;
    recovery_actions: number;
    health_score: number;
  };
  services: DemoService[];
  series: { time: string; cpu: number; memory: number; response_ms: number }[];
}

export interface Metric {
  id: number;
  service_id: number;
  timestamp: string;
  cpu_usage: number;
  memory_usage: number;
  network_in: number;
  network_out: number;
  disk_usage: number | null;
  response_time: number | null;
  error_rate: number;
}

export interface Service {
  id: number;
  service_name: string;
  container_id: string | null;
  service_type: string;
  status: ServiceStatus;
  created_at: string;
  updated_at: string;
  last_health_check: string | null;
  meta: Record<string, unknown>;
  latest_metric: Metric | null;
}
