import React, { createContext, useContext, useState, useEffect, ReactNode } from "react";
import { api } from "../api/client";

interface AuthContextType {
  token: string | null;
  login: (password: string) => Promise<void>;
  setupPassword: (password: string) => Promise<void>;
  logout: () => void;
  authenticated: boolean;
}

const AuthContext = createContext<AuthContextType | null>(null);

export function AuthProvider({ children }: { children: ReactNode }) {
  const [token, setToken] = useState<string | null>(() => {
    const saved = typeof window !== "undefined" ? localStorage.getItem("frs_token") : null;
    if (saved) {
      api.setToken(saved);
      return saved;
    }
    return api.getToken();
  });

  useEffect(() => {
    const saved = localStorage.getItem("frs_token");
    if (saved) {
      api.setToken(saved);
      setToken(saved);
    }
  }, []);

  const login = async (password: string) => {
    const res = await api.login(password);
    api.setToken(res.token);
    localStorage.setItem("frs_token", res.token);
    setToken(res.token);
  };

  const setupPassword = async (password: string) => {
    const res = await api.setupPassword(password);
    api.setToken(res.token);
    localStorage.setItem("frs_token", res.token);
    setToken(res.token);
  };

  const logout = () => {
    api.setToken(null);
    localStorage.removeItem("frs_token");
    setToken(null);
  };

  return (
    <AuthContext.Provider value={{ token, login, setupPassword, logout, authenticated: !!token }}>
      {children}
    </AuthContext.Provider>
  );
}

export function useAuth() {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error("useAuth must be used within AuthProvider");
  return ctx;
}