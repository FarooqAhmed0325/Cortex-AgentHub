import { useQueryClient } from "@tanstack/react-query";
import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from "react";
import { get, post, setAccessToken, setSessionExpiredHandler, setWorkspaceId, tryRefresh } from "./api";
import type { Me, Membership } from "./types";

interface AuthValue {
  status: "loading" | "anonymous" | "authenticated";
  me: Me | null;
  membership: Membership | null;
  workspaceId: string | null;
  can: (permission: string) => boolean;
  login: (email: string, password: string) => Promise<void>;
  register: (data: { email: string; password: string; full_name: string; workspace_name?: string }) => Promise<void>;
  logout: () => Promise<void>;
  switchWorkspace: (id: string) => void;
  reloadMe: () => Promise<void>;
}

const AuthContext = createContext<AuthValue | null>(null);
const WS_KEY = "agenthub.workspace";

export function AuthProvider({ children }: { children: ReactNode }) {
  const qc = useQueryClient();
  const [status, setStatus] = useState<AuthValue["status"]>("loading");
  const [me, setMe] = useState<Me | null>(null);
  const [workspaceId, setWs] = useState<string | null>(null);

  const applyMe = useCallback((data: Me) => {
    const stored = localStorage.getItem(WS_KEY);
    const chosen = data.workspaces.find((w) => w.workspace_id === stored) ?? data.workspaces[0] ?? null;
    setWorkspaceId(chosen?.workspace_id ?? null); // set synchronously so the very next request carries the header
    setWs(chosen?.workspace_id ?? null);
    setMe(data);
    setStatus("authenticated");
  }, []);

  const clear = useCallback(() => {
    setAccessToken(null);
    setWorkspaceId(null);
    setMe(null);
    setWs(null);
    setStatus("anonymous");
    qc.clear();
  }, [qc]);

  const reloadMe = useCallback(async () => { applyMe(await get<Me>("/auth/me")); }, [applyMe]);

  useEffect(() => {
    setSessionExpiredHandler(clear);
    (async () => {
      if (await tryRefresh()) {
        try { await reloadMe(); return; } catch { /* fall through */ }
      }
      setStatus("anonymous");
    })();
  }, [clear, reloadMe]);

  const login = useCallback(async (email: string, password: string) => {
    const t = await post<{ access_token: string }>("/auth/login", { email, password });
    setAccessToken(t.access_token);
    await reloadMe();
  }, [reloadMe]);

  const register = useCallback(async (data: { email: string; password: string; full_name: string; workspace_name?: string }) => {
    const t = await post<{ access_token: string }>("/auth/register", data);
    setAccessToken(t.access_token);
    await reloadMe();
  }, [reloadMe]);

  const logout = useCallback(async () => {
    try { await post("/auth/logout"); } catch { /* clear locally regardless */ }
    clear();
  }, [clear]);

  const switchWorkspace = useCallback((id: string) => {
    localStorage.setItem(WS_KEY, id);
    setWorkspaceId(id);
    setWs(id);
  }, []);

  const membership = useMemo(() => me?.workspaces.find((w) => w.workspace_id === workspaceId) ?? null, [me, workspaceId]);
  const can = useCallback((p: string) => !!membership?.permissions.includes(p), [membership]);

  const value = useMemo<AuthValue>(
    () => ({ status, me, membership, workspaceId, can, login, register, logout, switchWorkspace, reloadMe }),
    [status, me, membership, workspaceId, can, login, register, logout, switchWorkspace, reloadMe],
  );
  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth(): AuthValue {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error("useAuth must be used inside AuthProvider");
  return ctx;
}
