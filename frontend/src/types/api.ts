export type ServiceStatus = "healthy" | "warning" | "critical";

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
