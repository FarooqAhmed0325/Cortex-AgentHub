import { useAuth } from "./auth";

/** Workspace id used as the first element of every query key, so caches never leak across workspaces. */
export function useWs(): string {
  return useAuth().workspaceId ?? "none";
}
