'use client';

import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useState,
  type ReactNode,
} from 'react';
import { apiGet, apiPost } from '@/app/lib/api';

export interface AuthUser {
  id: string;
  email: string;
  name: string;
  role: string;
  is_admin: boolean;
  is_warden: boolean;
  roles: string[];
  hostel: string | null;
  status: string;
  can_assign: string[];
  can_revoke: string[];
  iam_ready: boolean;
}

interface AuthContextType {
  user: AuthUser | null;
  loading: boolean;
  logout: () => Promise<void>;
  isAdmin: boolean;
  isWarden: boolean;
  canAssign: string[];
  canRevoke: string[];
}

const AuthContext = createContext<AuthContextType>({
  user: null,
  loading: true,
  logout: async () => {},
  isAdmin: false,
  isWarden: false,
  canAssign: [],
  canRevoke: [],
});

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<AuthUser | null>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    apiGet('/api/auth/me', undefined, { redirectOn401: false })
      .then((data: AuthUser) => {
        if (!data || data.status !== 'active') {
          setUser(null);
          return;
        }
        setUser({
          ...data,
          roles: data.roles ?? [],
          can_assign: data.can_assign ?? [],
          can_revoke: data.can_revoke ?? [],
        });
      })
      .catch(() => setUser(null))
      .finally(() => setLoading(false));
  }, []);

  const logout = useCallback(async () => {
    try {
      const data = await apiPost('/api/auth/logout', undefined, {
        redirectOn401: false,
      });
      window.location.href = data?.logoutUrl || '/login';
    } catch {
      window.location.href = '/login';
    }
  }, []);

  return (
    <AuthContext.Provider
      value={{
        user,
        loading,
        logout,
        isAdmin: user?.is_admin === true,
        isWarden: user?.is_warden === true,
        canAssign: user?.can_assign ?? [],
        canRevoke: user?.can_revoke ?? [],
      }}
    >
      {children}
    </AuthContext.Provider>
  );
}

export function useAuth() {
  return useContext(AuthContext);
}
