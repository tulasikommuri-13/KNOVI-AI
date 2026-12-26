import React, { createContext, useCallback, useContext, useEffect, useState } from 'react';
import api from '../services/api';

const AuthContext = createContext(null);

export const AuthProvider = ({ children }) => {
  const [user, setUser] = useState(() => {
    try {
      const saved = localStorage.getItem('knovi_user');
      return saved ? JSON.parse(saved) : null;
    } catch {
      return null;
    }
  });
  const [token, setToken] = useState(() => localStorage.getItem('knovi_token'));
  const [loading, setLoading] = useState(Boolean(localStorage.getItem('knovi_token')));

  const clearSession = useCallback(() => {
    localStorage.removeItem('knovi_token');
    localStorage.removeItem('knovi_user');
    setToken(null);
    setUser(null);
  }, []);

  useEffect(() => {
    const onUnauthorized = () => clearSession();
    window.addEventListener('knovi:unauthorized', onUnauthorized);
    return () => window.removeEventListener('knovi:unauthorized', onUnauthorized);
  }, [clearSession]);

  useEffect(() => {
    if (!token) {
      setLoading(false);
      return;
    }
    let active = true;
    api
      .get('/auth/me')
      .then((res) => {
        if (!active) return;
        setUser(res.data);
        localStorage.setItem('knovi_user', JSON.stringify(res.data));
      })
      .catch(() => {
        if (!active) return;
        clearSession();
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, [token, clearSession]);

  const login = async (email, password) => {
    const res = await api.post('/auth/login', { email, password });
    localStorage.setItem('knovi_token', res.data.access_token);
    localStorage.setItem('knovi_user', JSON.stringify(res.data.user));
    setToken(res.data.access_token);
    setUser(res.data.user);
    return res.data.user;
  };

  const register = async (full_name, email, password) => {
    const res = await api.post('/auth/register', { full_name, email, password });
    localStorage.setItem('knovi_token', res.data.access_token);
    localStorage.setItem('knovi_user', JSON.stringify(res.data.user));
    setToken(res.data.access_token);
    setUser(res.data.user);
    return res.data.user;
  };

  const logout = async () => {
    try {
      await api.post('/auth/logout');
    } catch {
      // Ignore logout network errors
    }
    clearSession();
  };

  return (
    <AuthContext.Provider value={{ user, token, loading, login, register, logout, setUser }}>
      {children}
    </AuthContext.Provider>
  );
};

export const useAuth = () => {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error('useAuth must be used inside AuthProvider');
  return ctx;
};
