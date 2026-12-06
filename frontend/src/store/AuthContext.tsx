import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useState,
  type ReactNode,
} from 'react';

import { getAccessToken, setAuthTokens, setOnUnauthorized } from '../services/apiClient';
import { authService } from '../services/auth.service';
import { devicesService } from '../services/devices.service';
import type { Device, Profile } from '../types/api';

export const DEFAULT_UNLINKED_NOTICE =
  'This computer is not connected yet. Open this page on your Windows computer and install the Smart Technician Assistant to get started.';

interface AuthContextValue {
  user: Profile | null;
  linkedDevice: Device | null;
  hasLinkedDevice: boolean;
  unlinkedNotice: string;
  isInitializing: boolean;
  login: (email: string, password: string) => Promise<boolean>;
  register: (email: string, password: string, fullName?: string) => Promise<boolean>;
  logout: () => Promise<void>;
  refreshDeviceStatus: () => Promise<boolean>;
}

const AuthContext = createContext<AuthContextValue | null>(null);

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<Profile | null>(null);
  const [linkedDevice, setLinkedDevice] = useState<Device | null>(null);
  const [unlinkedNotice, setUnlinkedNotice] = useState<string>(DEFAULT_UNLINKED_NOTICE);
  const [isInitializing, setIsInitializing] = useState<boolean>(true);

  const clearSession = useCallback(() => {
    setAuthTokens(null, null);
    setUser(null);
    setLinkedDevice(null);
    setUnlinkedNotice(DEFAULT_UNLINKED_NOTICE);
  }, []);

  const refreshDeviceStatus = useCallback(async (): Promise<boolean> => {
    const res = await devicesService.getCurrent();
    setLinkedDevice(res.device);
    setUnlinkedNotice(res.unlinkedNotice ?? DEFAULT_UNLINKED_NOTICE);
    return res.hasLinkedDevice;
  }, []);

  useEffect(() => {
    setOnUnauthorized(clearSession);
    return () => setOnUnauthorized(null);
  }, [clearSession]);

  useEffect(() => {
    let active = true;
    async function restoreSession() {
      if (!getAccessToken()) {
        if (active) setIsInitializing(false);
        return;
      }
      try {
        const me = await authService.me();
        if (!active) return;
        setUser(me.user);
        setLinkedDevice(me.linkedDevice);
        if (!me.linkedDevice) {
          await refreshDeviceStatus();
        }
      } catch {
        if (active) clearSession();
      } finally {
        if (active) setIsInitializing(false);
      }
    }
    void restoreSession();
    return () => {
      active = false;
    };
  }, [clearSession, refreshDeviceStatus]);

  const login = useCallback(async (email: string, password: string): Promise<boolean> => {
    const res = await authService.login(email, password);
    setUser(res.user);
    setLinkedDevice(res.linkedDevice);
    if (res.linkedDevice) {
      return true;
    }
    return refreshDeviceStatus();
  }, [refreshDeviceStatus]);

  const register = useCallback(
    async (email: string, password: string, fullName?: string): Promise<boolean> => {
      const res = await authService.register(email, password, fullName);
      setUser(res.user);
      setLinkedDevice(res.linkedDevice);
      setUnlinkedNotice(DEFAULT_UNLINKED_NOTICE);
      return res.linkedDevice !== null;
    },
    [],
  );

  const logout = useCallback(async () => {
    await authService.logout();
    clearSession();
  }, [clearSession]);

  const value = useMemo<AuthContextValue>(
    () => ({
      user,
      linkedDevice,
      hasLinkedDevice: linkedDevice !== null,
      unlinkedNotice,
      isInitializing,
      login,
      register,
      logout,
      refreshDeviceStatus,
    }),
    [
      user,
      linkedDevice,
      unlinkedNotice,
      isInitializing,
      login,
      register,
      logout,
      refreshDeviceStatus,
    ],
  );

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth(): AuthContextValue {
  const ctx = useContext(AuthContext);
  if (!ctx) {
    throw new Error('useAuth must be used inside AuthProvider');
  }
  return ctx;
}
