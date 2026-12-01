import type { ServiceStatus } from "../types/api";

export const statusColor: Record<ServiceStatus, string> = {
  healthy: "text-ok",
  warning: "text-warn",
  critical: "text-crit",
};

export const statusDot: Record<ServiceStatus, string> = {
  healthy: "bg-ok",
  warning: "bg-warn",
  critical: "bg-crit",
};

export function riskLevel(score: number): { label: string; color: string } {
  if (score >= 80) return { label: "Critical", color: "text-crit" };
  if (score >= 60) return { label: "High", color: "text-crit" };
  if (score >= 30) return { label: "Moderate", color: "text-warn" };
  return { label: "Low", color: "text-ok" };
}
