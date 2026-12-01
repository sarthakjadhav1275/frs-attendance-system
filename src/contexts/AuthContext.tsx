import { createContext, useContext, useState, useEffect, ReactNode } from "react";
import { api, Role, roleAtLeast } from "../api/client";

interface AuthContextType {
  token: string | null;
  role: Role | null;
  label: string | null;
  accountId: string | null;
  institute: string | null;
  login: (password: string) => Promise<Role>;
  setupPassword: (password: string) => Promise<Role>;
  logout: () => void;
  refresh: () => Promise<void>;
  hasRole: (minimum: Role) => boolean;
  authenticated: boolean;
}

const AuthContext = createContext<AuthContextType | null>(null);

const TOKEN_KEY = "frs_token";
const ROLE_KEY = "frs_role";
const LABEL_KEY = "frs_label";

function readStored(key: string): string | null {
  if (typeof window === "undefined") return null;
  return localStorage.getItem(key);
}

export function AuthProvider({ children }: { children: ReactNode }) {
  const [token, setToken] = useState<string | null>(() => {
    const saved = readStored(TOKEN_KEY);
    if (saved) {
      api.setToken(saved);
      return saved;
    }
    return api.getToken();
  });
  const [role, setRole] = useState<Role | null>(() => readStored(ROLE_KEY) as Role | null);
  const [label, setLabel] = useState<string | null>(() => readStored(LABEL_KEY));
  const [accountId, setAccountId] = useState<string | null>(null);
  const [institute, setInstitute] = useState<string | null>(null);

  const persist = (nextToken: string | null, nextRole: Role | null, nextLabel: string | null) => {
    api.setToken(nextToken);
    setToken(nextToken);
    setRole(nextRole);
    setLabel(nextLabel);

    if (nextToken) {
      localStorage.setItem(TOKEN_KEY, nextToken);
    } else {
      localStorage.removeItem(TOKEN_KEY);
    }
    if (nextRole) localStorage.setItem(ROLE_KEY, nextRole);
    else localStorage.removeItem(ROLE_KEY);
    if (nextLabel) localStorage.setItem(LABEL_KEY, nextLabel);
    else localStorage.removeItem(LABEL_KEY);
  };

  const refresh = async () => {
    const saved = readStored(TOKEN_KEY);
    if (!saved) return;
    api.setToken(saved);
    try {
      const me = await api.me();
      persist(saved, me.role, me.label);
      setAccountId(me.account_id);
      setInstitute(me.institute);
    } catch {
      // A stale token is cleared by the axios 401 interceptor.
    }
  };

  useEffect(() => {
    const saved = readStored(TOKEN_KEY);
    if (!saved) return;
    api.setToken(saved);
    setToken(saved);
    // The stored role may be stale (demoted or deactivated), so confirm it.
    refresh();
  }, []);

  const login = async (password: string): Promise<Role> => {
    const res = await api.login(password);
    persist(res.token, res.role, res.label);
    const me = await api.me().catch(() => null);
    if (me) {
      setAccountId(me.account_id);
      setInstitute(me.institute);
    }
    return res.role;
  };

  const setupPassword = async (password: string): Promise<Role> => {
    const res = await api.setupPassword(password);
    persist(res.token, res.role, res.label);
    const me = await api.me().catch(() => null);
    if (me) {
      setAccountId(me.account_id);
      setInstitute(me.institute);
    }
    return res.role;
  };

  const logout = () => {
    // Best effort: revoke server-side, but never block the client on it.
    api.logout().catch(() => {});
    persist(null, null, null);
    setAccountId(null);
    setInstitute(null);
  };

  const hasRole = (minimum: Role) => roleAtLeast(role, minimum);

  return (
    <AuthContext.Provider
      value={{
        token,
        role,
        label,
        accountId,
        institute,
        login,
        setupPassword,
        logout,
        refresh,
        hasRole,
        authenticated: !!token,
      }}
    >
      {children}
    </AuthContext.Provider>
  );
}

export function useAuth() {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error("useAuth must be used within AuthProvider");
  return ctx;
}
