export const API_BASE_URL =
  process.env.NEXT_PUBLIC_API_URL?.replace(/\/$/, "") || "/api/v1";

export const BACKEND_ROOT_URL =
  API_BASE_URL.startsWith("/") ? "" : API_BASE_URL.replace(/\/api\/v1$/, "");

export interface AuthSession {
  access_token: string;
  role: string;
  user_id: string;
  full_name: string;
  email: string;
}

const SESSION_KEY = "ghost_paper_session_v1";
const ROLE_CACHE_KEY = "ghost_paper_role_sessions_v1";
const AUTO_SWITCH_KEY = "ghost_paper_demo_autoswitch_v1";

function notifySessionChange(): void {
  if (typeof window !== "undefined") {
    window.dispatchEvent(new Event("ghost-session-changed"));
  }
}

export function isDemoAutoSwitchEnabled(): boolean {
  if (typeof window === "undefined") return true;
  const v = localStorage.getItem(AUTO_SWITCH_KEY);
  return v === null ? true : v === "true";
}

export function setDemoAutoSwitchEnabled(enabled: boolean): void {
  if (typeof window !== "undefined") {
    localStorage.setItem(AUTO_SWITCH_KEY, enabled ? "true" : "false");
    notifySessionChange();
  }
}

export function saveSession(session: AuthSession): void {
  if (typeof window !== "undefined") {
    localStorage.setItem(SESSION_KEY, JSON.stringify(session));
    try {
      const cache = JSON.parse(localStorage.getItem(ROLE_CACHE_KEY) || "{}") as Record<string, AuthSession>;
      cache[session.role] = session;
      localStorage.setItem(ROLE_CACHE_KEY, JSON.stringify(cache));
    } catch {
      // ignore storage quota errors
    }
    notifySessionChange();
  }
}

export function loadSession(): AuthSession | null {
  if (typeof window === "undefined") return null;
  const raw = localStorage.getItem(SESSION_KEY);
  if (!raw) return null;
  try {
    return JSON.parse(raw) as AuthSession;
  } catch {
    return null;
  }
}

function loadCachedRoleSession(allowedRoles: string[]): AuthSession | null {
  if (typeof window === "undefined") return null;
  try {
    const cache = JSON.parse(localStorage.getItem(ROLE_CACHE_KEY) || "{}") as Record<string, AuthSession>;
    for (const r of allowedRoles) {
      if (cache[r]?.access_token) return cache[r];
    }
  } catch {
    // ignore
  }
  return null;
}

export function clearSession(): void {
  if (typeof window !== "undefined") {
    localStorage.removeItem(SESSION_KEY);
    localStorage.removeItem(ROLE_CACHE_KEY);
    notifySessionChange();
  }
}

export async function apiRequest<T = unknown>(
  path: string,
  options: RequestInit = {},
  tokenOverride?: string
): Promise<T> {
  const session = loadSession();
  const token = tokenOverride !== undefined ? tokenOverride : session?.access_token;
  const headers = new Headers(options.headers || {});
  if (token) {
    headers.set("Authorization", `Bearer ${token}`);
  }
  if (options.body && !(options.body instanceof FormData) && !headers.has("Content-Type")) {
    headers.set("Content-Type", "application/json");
  }

  const res = await fetch(`${API_BASE_URL}${path}`, {
    ...options,
    headers,
  });

  const text = await res.text();
  let data: unknown = text;
  try {
    data = text ? JSON.parse(text) : {};
  } catch {
    data = text;
  }

  if (!res.ok) {
    const detail =
      typeof data === "object" && data !== null && "detail" in data
        ? String((data as { detail: unknown }).detail)
        : String(data || res.statusText);
    throw new Error(`${res.status}: ${detail}`);
  }

  return data as T;
}

export async function loginSilently(email: string, password: string): Promise<AuthSession> {
  const res = await apiRequest<{
    access_token: string;
    role: string;
    user_id: string;
    full_name: string;
  }>(
    "/auth/login",
    {
      method: "POST",
      body: JSON.stringify({ email, password }),
    },
    ""
  );

  return {
    access_token: res.access_token,
    role: res.role,
    user_id: res.user_id,
    full_name: res.full_name,
    email,
  };
}

export async function loginWithCredentials(email: string, password: string): Promise<AuthSession> {
  const session = await loginSilently(email, password);
  saveSession(session);
  return session;
}

export async function ensurePortalRole(
  allowedRoles: string[],
  defaultDemoEmail: string,
  forceDemoSwitch = false
): Promise<{ session: AuthSession | null; switched: boolean; mismatchRole: string | null }> {
  const current = loadSession();
  if (current && allowedRoles.includes(current.role)) {
    return { session: current, switched: false, mismatchRole: null };
  }

  const autoSwitch = forceDemoSwitch || isDemoAutoSwitchEnabled();
  if (!autoSwitch) {
    return { session: current, switched: false, mismatchRole: current?.role || "GUEST" };
  }

  const cached = loadCachedRoleSession(allowedRoles);
  if (cached) {
    saveSession(cached);
    return { session: cached, switched: true, mismatchRole: null };
  }

  try {
    const fresh = await loginWithCredentials(defaultDemoEmail, "GhostPaper@2026");
    return { session: fresh, switched: true, mismatchRole: null };
  } catch {
    return { session: current, switched: false, mismatchRole: current?.role || "GUEST" };
  }
}

export async function checkBackendRootHealth(): Promise<{ status: string; service: string } | null> {
  try {
    const res = await fetch(`${BACKEND_ROOT_URL}/health`, { cache: "no-store" });
    if (!res.ok) return null;
    return (await res.json()) as { status: string; service: string };
  } catch {
    return null;
  }
}
