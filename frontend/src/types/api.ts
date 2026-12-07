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
  latest_risk_score: number | null;
  latest_risk_level: string | null;
  anomaly_detected: boolean | null;
}

export interface MonitoringStatus {
  collector_enabled: boolean;
  interval_seconds: number;
  prometheus_url: string;
  prometheus_reachable: boolean | null;
  last_tick: string | null;
  ticks: number;
  last_error: string | null;
  targets: { name: string; container: string; url: string; source: string; consecutive_failures: number }[];
}

export interface Contribution {
  feature: string; label: string; value: number; unit: string; normal_mean: number; deviation_sigma: number; weight: number;
}

export interface Prediction {
  id: number; service_id: number; service_name: string | null; timestamp: string;
  risk_score: number; risk_level: string; anomaly_detected: boolean; predicted_failure: boolean;
  explanation: string | null; model_version: string;
  contributing_features: { top: Contribution[]; anomaly_score: number; model_probability: number; suggested_action: string } | null;
}

export interface AnalyzeResult {
  service_id: number; service_name: string; timestamp: string; risk_score: number; risk_level: string;
  anomaly_detected: boolean; anomaly_score: number; predicted_failure: boolean; model_probability: number;
  explanation: string; contributing_features: Contribution[]; suggested_action: string; model_version: string; note: string;
}

export interface ModelStatus {
  ready: boolean; model_version: string | null; anomaly_model: string; risk_model: string; trained_at: string | null;
  data_source: string | null; horizon_description: string; disclaimer: string;
}

interface Metrics { precision: number; recall: number; f1: number; confusion_matrix: { tn: number; fp: number; fn: number; tp: number }; roc_auc?: number }
export interface Evaluation {
  data_source: string;
  anomaly_detector: { algorithm: string; metrics: Metrics & { note: string } };
  risk_model: { algorithm: string; metrics: Metrics & { note: string } };
}

export interface Incident {
  id: number; service_id: number; service_name: string | null; incident_type: string; severity: string;
  description: string; status: string; created_at: string; resolved_at: string | null; resolution: string | null;
}

export interface HealingAction {
  id: number; service_id: number; service_name: string | null; incident_id: number | null; action_type: string;
  action_status: string; reason: string; started_at: string; completed_at: string | null;
  duration_seconds: number | null; result: string | null; execution_mode: string;
}

export interface IncidentDetail extends Incident { healing_actions: HealingAction[] }

export interface HealingStatus {
  auto_healing_enabled: boolean; kill_switch: boolean; safe_mode: boolean; mode: string;
  recovery_cooldown_seconds: number; max_recovery_attempts: number; observation_window: number; risk_threshold: number;
  allowed_services: string[];
  allowed_actions: { action: string; disruptive: boolean; description: string }[];
  in_flight: { id: number; service: string; action_type: string }[];
  last_24h: Record<string, number>;
}

export interface OverviewService {
  id: number; name: string; container_id: string | null; status: ServiceStatus; cpu: number | null; memory: number | null;
  response_ms: number | null; risk_score: number | null; risk_level: string | null; anomaly_detected: boolean | null;
}

export interface Overview {
  summary: { total_services: number; healthy: number; warning: number; critical: number; unknown: number; active_incidents: number;
    recovery_actions: number; recovery_success: number; recovery_failed: number; health_score: number | null };
  services: OverviewService[];
  risk_distribution: Record<string, number>;
  series: { time: string; cpu: number | null; memory: number | null; response_ms: number | null; net_in: number; net_out: number }[];
  recent_incidents: Incident[];
  system: { collector_enabled: boolean; last_tick: string | null; source: string; models_ready: boolean; model_version: string | null; interval_seconds: number };
}

export interface ActivityItem { id: string; type: string; time: string; severity: string; service: string; title: string; detail: string }

export interface AppSettings {
  auto_healing_enabled: boolean; kill_switch: boolean; safe_mode: boolean; recovery_cooldown_seconds: number;
  max_recovery_attempts: number; observation_window: number; risk_threshold: number; risk_moderate: number; risk_high: number;
  risk_critical: number; anomaly_threshold: number | null; action_timeout_seconds: number; collection_interval_seconds: number;
  notifications_enabled: boolean; notify_min_severity: string;
}
