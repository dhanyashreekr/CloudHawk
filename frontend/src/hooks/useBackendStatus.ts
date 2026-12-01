import { useQuery } from "@tanstack/react-query";
import { api } from "../services/api";

export type BackendState = "checking" | "connected" | "degraded" | "offline";

export function useBackendStatus() {
  const health = useQuery({ queryKey: ["health"], queryFn: api.health, refetchInterval: 10_000 });
  const ready = useQuery({ queryKey: ["ready"], queryFn: api.ready, refetchInterval: 10_000, retry: 0 });

  let state: BackendState = "checking";
  if (health.isError) state = "offline";
  else if (health.data && ready.isError) state = "degraded";
  else if (health.data && ready.data) state = "connected";

  return { state, version: health.data?.version, environment: health.data?.environment };
}
