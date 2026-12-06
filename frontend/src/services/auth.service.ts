import { apiClient, setAuthTokens } from './apiClient';
import type { AuthResponse, MeResponse } from '../types/api';

export const authService = {
  async register(email: string, password: string, fullName?: string): Promise<AuthResponse> {
    const res = await apiClient.post<AuthResponse>('/auth/register', {
      email,
      password,
      fullName: fullName?.trim() || undefined,
    });
    setAuthTokens(res.accessToken, res.refreshToken);
    return res;
  },

  async login(email: string, password: string): Promise<AuthResponse> {
    const res = await apiClient.post<AuthResponse>('/auth/login', { email, password });
    setAuthTokens(res.accessToken, res.refreshToken);
    return res;
  },

  async logout(): Promise<void> {
    try {
      await apiClient.post<void>('/auth/logout');
    } finally {
      setAuthTokens(null, null);
    }
  },

  async me(): Promise<MeResponse> {
    return apiClient.get<MeResponse>('/auth/me');
  },
};
