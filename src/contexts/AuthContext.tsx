import React, { createContext, useContext, useState, useCallback, useEffect } from 'react';

// ─── Types ────────────────────────────────────────────────────────────────────

export interface AuthUser {
  id: string;
  name: string;
  email: string;
  nidn: string;
  department: string;
  institution: string;
  avatarInitials: string;
  avatarUrl?: string | null;
  provider?: string;
  role: string;
  needsPasswordChange?: boolean;
  lastLogin: string;
}

interface AuthContextType {
  user: AuthUser | null;
  isAuthenticated: boolean;
  isLoading: boolean;
  login: (email: string, password: string) => Promise<{ success: boolean; error?: string }>;
  loginWithGoogle: (accessToken: string) => Promise<{ success: boolean; error?: string }>;
  logout: () => void;
  updateProfile: (partial: Partial<Pick<AuthUser, 'name' | 'department'>>) => Promise<void> | void;
  changePassword: (
    currentPassword: string,
    newPassword: string
  ) => Promise<{ success: boolean; error?: string; message?: string }>;
}

const STORAGE_KEY = 'gitcontrib-auth-session';
const TOKEN_KEY = 'gitcontrib-auth-token';
const API_BASE_URL = import.meta.env.VITE_API_BASE_URL || 'http://localhost:8000';

// ─── Context ──────────────────────────────────────────────────────────────────

const AuthContext = createContext<AuthContextType | undefined>(undefined);

export function AuthProvider({ children }: { children: React.ReactNode }) {
  // Restore from sessionStorage so refresh keeps you logged in within the tab
  const [user, setUser] = useState<AuthUser | null>(() => {
    try {
      const stored = sessionStorage.getItem(STORAGE_KEY);
      return stored ? (JSON.parse(stored) as AuthUser) : null;
    } catch {
      return null;
    }
  });
  const [isLoading, setIsLoading] = useState(false);

  // Sync profile from backend if token exists
  useEffect(() => {
    const token = sessionStorage.getItem(TOKEN_KEY);
    if (!token) return;

    fetch(`${API_BASE_URL}/api/auth/me`, {
      headers: {
        Authorization: `Bearer ${token}`,
      },
    })
      .then((res) => (res.ok ? res.json() : null))
      .then((data) => {
        if (data?.user) {
          setUser(data.user);
          sessionStorage.setItem(STORAGE_KEY, JSON.stringify(data.user));
        }
      })
      .catch((err) => {
        console.debug('Session check skipped:', err);
      });
  }, []);

  const persistAuth = useCallback((loggedUser: AuthUser, token?: string) => {
    setUser(loggedUser);
    sessionStorage.setItem(STORAGE_KEY, JSON.stringify(loggedUser));
    if (token) {
      sessionStorage.setItem(TOKEN_KEY, token);
    }
  }, []);

  const login = useCallback(
    async (email: string, password: string): Promise<{ success: boolean; error?: string }> => {
      setIsLoading(true);

      const trimmedEmail = email.trim();
      if (!trimmedEmail) {
        setIsLoading(false);
        return { success: false, error: 'Email institusi / akun wajib diisi.' };
      }
      if (!password) {
        setIsLoading(false);
        return { success: false, error: 'Kata sandi wajib diisi.' };
      }

      try {
        const response = await fetch(`${API_BASE_URL}/api/auth/login`, {
          method: 'POST',
          headers: {
            'Content-Type': 'application/json',
          },
          body: JSON.stringify({
            email: trimmedEmail,
            password,
          }),
        });

        const data = await response.json().catch(() => null);

        if (!response.ok) {
          setIsLoading(false);
          return {
            success: false,
            error: data?.detail || 'Autentikasi gagal. Silakan periksa kembali email dan kata sandi.',
          };
        }

        persistAuth(data.user, data.access_token);
        setIsLoading(false);
        return { success: true };
      } catch {
        setIsLoading(false);
        return {
          success: false,
          error: 'Gagal terhubung ke server backend GitContrib (http://localhost:8000). Pastikan server aktif.',
        };
      }
    },
    [persistAuth]
  );

  const loginWithGoogle = useCallback(
    async (accessToken: string): Promise<{ success: boolean; error?: string }> => {
      setIsLoading(true);
      try {
        const response = await fetch(`${API_BASE_URL}/api/auth/google`, {
          method: 'POST',
          headers: {
            'Content-Type': 'application/json',
          },
          body: JSON.stringify({ access_token: accessToken }),
        });

        const data = await response.json().catch(() => null);

        if (!response.ok) {
          setIsLoading(false);
          return {
            success: false,
            error: data?.detail || 'Login dengan Google gagal. Silakan coba lagi.',
          };
        }

        persistAuth(data.user, data.access_token);
        setIsLoading(false);
        return { success: true };
      } catch {
        setIsLoading(false);
        return {
          success: false,
          error: 'Gagal terhubung ke server backend GitContrib (http://localhost:8000). Pastikan server aktif.',
        };
      }
    },
    [persistAuth]
  );

  const logout = useCallback(async () => {
    const token = sessionStorage.getItem(TOKEN_KEY);
    if (token) {
      try {
        await fetch(`${API_BASE_URL}/api/auth/logout`, {
          method: 'POST',
          headers: {
            Authorization: `Bearer ${token}`,
          },
        });
      } catch {
        // ignore logout network errors
      }
    }
    setUser(null);
    sessionStorage.removeItem(STORAGE_KEY);
    sessionStorage.removeItem(TOKEN_KEY);
  }, []);

  const updateProfile = useCallback(
    async (partial: Partial<Pick<AuthUser, 'name' | 'department'>>) => {
      setUser((prev) => {
        if (!prev) return prev;
        const updated = { ...prev, ...partial };
        sessionStorage.setItem(STORAGE_KEY, JSON.stringify(updated));
        return updated;
      });

      const token = sessionStorage.getItem(TOKEN_KEY);
      if (token) {
        try {
          const res = await fetch(`${API_BASE_URL}/api/auth/profile`, {
            method: 'PUT',
            headers: {
              'Content-Type': 'application/json',
              Authorization: `Bearer ${token}`,
            },
            body: JSON.stringify({
              name: partial.name,
              department: partial.department,
            }),
          });
          if (res.ok) {
            const data = await res.json();
            if (data?.user) {
              setUser(data.user);
              sessionStorage.setItem(STORAGE_KEY, JSON.stringify(data.user));
            }
          }
        } catch (err) {
          console.warn('Gagal sinkronisasi update profil ke database:', err);
        }
      }
    },
    []
  );

  const changePassword = useCallback(
    async (
      currentPassword: string,
      newPassword: string
    ): Promise<{ success: boolean; error?: string; message?: string }> => {
      const token = sessionStorage.getItem(TOKEN_KEY);
      if (!token) {
        return { success: false, error: 'Sesi login tidak ditemukan. Silakan login ulang.' };
      }

      try {
        const res = await fetch(`${API_BASE_URL}/api/auth/password`, {
          method: 'PUT',
          headers: {
            'Content-Type': 'application/json',
            Authorization: `Bearer ${token}`,
          },
          body: JSON.stringify({
            current_password: currentPassword,
            new_password: newPassword,
          }),
        });

        const data = await res.json().catch(() => null);
        if (!res.ok) {
          return {
            success: false,
            error: data?.detail || 'Gagal mengubah kata sandi.',
          };
        }

        if (data?.user) {
          setUser(data.user);
          sessionStorage.setItem(STORAGE_KEY, JSON.stringify(data.user));
        }

        return {
          success: true,
          message: data?.message || 'Kata sandi berhasil diperbarui.',
        };
      } catch {
        return {
          success: false,
          error: 'Gagal terhubung ke server backend untuk mengubah kata sandi.',
        };
      }
    },
    []
  );

  return (
    <AuthContext.Provider
      value={{
        user,
        isAuthenticated: Boolean(user),
        isLoading,
        login,
        loginWithGoogle,
        logout,
        updateProfile,
        changePassword,
      }}
    >
      {children}
    </AuthContext.Provider>
  );
}

export function useAuth() {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error('useAuth must be used within AuthProvider');
  return ctx;
}
