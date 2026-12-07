import type { ServiceStatus } from "../types/api";

export const statusColor: Record<ServiceStatus, string> = {
  healthy: "text-ok",
  warning: "text-warn",
  critical: "text-crit",
  unknown: "text-mute",
};

export const statusDot: Record<ServiceStatus, string> = {
  healthy: "bg-ok",
  warning: "bg-warn",
  critical: "bg-crit",
  unknown: "bg-mute",
};

export function riskLevel(score: number): { label: string; color: string } {
  if (score >= 80) return { label: "Critical", color: "text-crit" };
  if (score >= 60) return { label: "High", color: "text-crit" };
  if (score >= 30) return { label: "Moderate", color: "text-warn" };
  return { label: "Low", color: "text-ok" };
}

export function timeAgo(iso: string | null): string {
  if (!iso) return "never";
  const s = Math.max(0, Math.round((Date.now() - new Date(iso).getTime()) / 1000));
  if (s < 60) return `${s}s ago`;
  if (s < 3600) return `${Math.floor(s / 60)}m ago`;
  if (s < 86400) return `${Math.floor(s / 3600)}h ago`;
  return `${Math.floor(s / 86400)}d ago`;
}

export function formatUptime(seconds: unknown): string {
  if (typeof seconds !== "number") return "–";
  if (seconds < 60) return `${seconds}s`;
  if (seconds < 3600) return `${Math.floor(seconds / 60)}m`;
  if (seconds < 86400) return `${Math.floor(seconds / 3600)}h ${Math.floor((seconds % 3600) / 60)}m`;
  return `${Math.floor(seconds / 86400)}d ${Math.floor((seconds % 86400) / 3600)}h`;
}

export const clock = (iso: string) => new Date(iso).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });
