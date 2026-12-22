import { createContext, useCallback, useContext, useEffect, useState } from 'react';
import api from '../api/client';

const AuthContext = createContext(null);

export function AuthProvider({ children }) {
  const [user, setUser] = useState(null);
  const [loading, setLoading] = useState(true);

  const loadUser = useCallback(async () => {
    const token = localStorage.getItem('rajevo_token') || sessionStorage.getItem('rajevo_token');
    if (!token) {
      setUser(null);
      setLoading(false);
      return;
    }
    try {
      const { data } = await api.get('/api/auth/me');
      setUser(data);
    } catch {
      localStorage.removeItem('rajevo_token');
      sessionStorage.removeItem('rajevo_token');
      setUser(null);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadUser();
  }, [loadUser]);

  const login = async (email, password, rememberMe = false) => {
    const { data } = await api.post('/api/auth/login', {
      email,
      password,
      remember_me: rememberMe,
    });
    if (rememberMe) {
      localStorage.setItem('rajevo_token', data.access_token);
      sessionStorage.removeItem('rajevo_token');
    } else {
      sessionStorage.setItem('rajevo_token', data.access_token);
      localStorage.removeItem('rajevo_token');
    }
    setUser(data.user);
    return data;
  };

  const logout = async () => {
    try {
      await api.post('/api/auth/logout');
    } catch {
      // ignore
    }
    localStorage.removeItem('rajevo_token');
    sessionStorage.removeItem('rajevo_token');
    setUser(null);
  };

  const hasPermission = useCallback(
    (code) => {
      if (!user) return false;
      if (user.role === 'ADMIN') return true;
      return Array.isArray(user.permissions) && (user.permissions.includes('*') || user.permissions.includes(code));
    },
    [user]
  );

  return (
    <AuthContext.Provider value={{ user, loading, login, logout, refreshUser: loadUser, hasPermission }}>
      {children}
    </AuthContext.Provider>
  );
}

export function useAuth() {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error('useAuth must be used inside AuthProvider');
  return ctx;
}
