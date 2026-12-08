import React, { createContext, useCallback, useContext, useEffect, useMemo, useState } from 'react';
import { USE_REAL_API } from '../config/runtime';
import { getMe, login as loginRequest } from '../services/api';
import { UserProfile } from '../types/api';
import { getToken, setToken } from '../services/auth';

const MOCK_USER: UserProfile = {
  login: 'teacher_1',
  role: 'teacher',
  first_name: 'Sarah',
  last_name: 'Lee',
  birth_date: '',
  google_email: null,
  google_connected: false,
  created_at: null,
};

interface AuthContextType {
  user: UserProfile | null;
  loading: boolean;
  login: (loginName: string, password: string) => Promise<void>;
  logout: () => void;
  refresh: () => Promise<void>;
}

const AuthContext = createContext<AuthContextType | undefined>(undefined);

export function AuthProvider({ children }: { children: React.ReactNode }) {
  const [user, setUser] = useState<UserProfile | null>(null);
  const [loading, setLoading] = useState(true);

  const refresh = useCallback(async () => {
    if (!USE_REAL_API) {
      setUser(MOCK_USER);
      setLoading(false);
      return;
    }
    if (!getToken()) {
      setUser(null);
      setLoading(false);
      return;
    }
    try {
      setUser(await getMe());
    } catch {
      setToken(null);
      setUser(null);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    const onUnauthorized = () => setUser(null);
    window.addEventListener('sapient-ai:unauthorized', onUnauthorized);
    void refresh();
    return () => window.removeEventListener('sapient-ai:unauthorized', onUnauthorized);
  }, [refresh]);

  const login = useCallback(async (loginName: string, password: string) => {
    const result = await loginRequest(loginName, password);
    setToken(result.token);
    setUser(result.user);
  }, []);

  const logout = useCallback(() => {
    setToken(null);
    setUser(null);
  }, []);

  const value = useMemo<AuthContextType>(() => ({ user, loading, login, logout, refresh }), [
    user,
    loading,
    login,
    logout,
    refresh,
  ]);

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth(): AuthContextType {
  const context = useContext(AuthContext);
  if (!context) throw new Error('useAuth must be used within AuthProvider');
  return context;
}
