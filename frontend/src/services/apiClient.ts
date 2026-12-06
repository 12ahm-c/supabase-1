import type { ApiEnvelope, ApiError, RefreshResponse } from '../types/api';
import { handleMockRequest } from './mockAdapter';

export class ApiRequestError extends Error {
  readonly status: number;
  readonly code: string;
  readonly fields?: Record<string, string>;

  constructor(status: number, error: ApiError) {
    super(error.message);
    this.status = status;
    this.code = error.code;
    this.fields = error.fields;
  }
}

interface TokenStore {
  accessToken: string | null;
  refreshToken: string | null;
}

const tokenStore: TokenStore = {
  accessToken: sessionStorage.getItem('spt_access_token'),
  refreshToken: sessionStorage.getItem('spt_refresh_token'),
};

let onUnauthorizedCallback: (() => void) | null = null;
let refreshPromise: Promise<boolean> | null = null;

export function setAuthTokens(accessToken: string | null, refreshToken: string | null): void {
  tokenStore.accessToken = accessToken;
  tokenStore.refreshToken = refreshToken;
  if (accessToken) {
    sessionStorage.setItem('spt_access_token', accessToken);
  } else {
    sessionStorage.removeItem('spt_access_token');
  }
  if (refreshToken) {
    sessionStorage.setItem('spt_refresh_token', refreshToken);
  } else {
    sessionStorage.removeItem('spt_refresh_token');
  }
}

export function getAccessToken(): string | null {
  return tokenStore.accessToken;
}

export function setOnUnauthorized(cb: (() => void) | null): void {
  onUnauthorizedCallback = cb;
}

function getBaseUrl(): string {
  return (import.meta.env.VITE_API_BASE_URL as string | undefined) || 'http://localhost:8000/v1';
}

function useMocks(): boolean {
  return import.meta.env.VITE_USE_MOCKS === 'true';
}

async function performRefresh(): Promise<boolean> {
  if (!tokenStore.refreshToken) {
    return false;
  }
  if (refreshPromise) {
    return refreshPromise;
  }

  refreshPromise = (async () => {
    try {
      const response = await executeRawRequest<RefreshResponse>(
        'POST',
        '/auth/refresh',
        { refreshToken: tokenStore.refreshToken },
        false,
      );
      if (response) {
        setAuthTokens(response.accessToken, response.refreshToken);
        return true;
      }
      return false;
    } catch {
      setAuthTokens(null, null);
      if (onUnauthorizedCallback) {
        onUnauthorizedCallback();
      }
      return false;
    } finally {
      refreshPromise = null;
    }
  })();

  return refreshPromise;
}

async function executeRawRequest<T>(
  method: string,
  path: string,
  body?: unknown,
  allowRetry = true,
): Promise<T> {
  if (path.startsWith('/agent')) {
    throw new ApiRequestError(403, {
      code: 'FORBIDDEN',
      message: 'لا يجوز لتطبيق الويب استدعاء نقاط نهاية Agent.',
    });
  }

  if (useMocks()) {
    const mockRes = await handleMockRequest<T>(method, path, body);
    if (mockRes.status === 204 || mockRes.payload === null) {
      return undefined as T;
    }
    if (!mockRes.payload.success || mockRes.payload.error) {
      throw new ApiRequestError(
        mockRes.status,
        mockRes.payload.error ?? { code: 'INTERNAL', message: 'خطأ في المحاكاة' },
      );
    }
    return mockRes.payload.data as T;
  }

  const headers: Record<string, string> = {
    Accept: 'application/json',
  };
  if (body !== undefined) {
    headers['Content-Type'] = 'application/json';
  }
  if (tokenStore.accessToken) {
    headers.Authorization = `Bearer ${tokenStore.accessToken}`;
  }

  const res = await fetch(`${getBaseUrl()}${path}`, {
    method,
    headers,
    body: body !== undefined ? JSON.stringify(body) : undefined,
  });

  if (res.status === 204) {
    return undefined as T;
  }

  const envelope = (await res.json()) as ApiEnvelope<T>;

  if (
    res.status === 401 &&
    envelope?.error?.code === 'TOKEN_EXPIRED' &&
    allowRetry &&
    path !== '/auth/refresh'
  ) {
    const refreshed = await performRefresh();
    if (refreshed) {
      return executeRawRequest<T>(method, path, body, false);
    }
  }

  if (!res.ok || !envelope.success) {
    throw new ApiRequestError(
      res.status,
      envelope?.error ?? {
        code: 'INTERNAL',
        message: 'تعذر إتمام الطلب مع الخادم.',
      },
    );
  }

  return envelope.data as T;
}

export const apiClient = {
  get<T>(path: string): Promise<T> {
    return executeRawRequest<T>('GET', path);
  },
  post<T>(path: string, body?: unknown): Promise<T> {
    return executeRawRequest<T>('POST', path, body);
  },
  patch<T>(path: string, body?: unknown): Promise<T> {
    return executeRawRequest<T>('PATCH', path, body);
  },
  delete<T>(path: string, body?: unknown): Promise<T> {
    return executeRawRequest<T>('DELETE', path, body);
  },
  async postEventStream(path: string, body: unknown): Promise<Response> {
    if (useMocks()) throw new Error('Live response streaming is unavailable in mock mode.');
    const request = async (allowRetry: boolean): Promise<Response> => {
      const headers: Record<string, string> = { Accept: 'text/event-stream', 'Content-Type': 'application/json' };
      if (tokenStore.accessToken) headers.Authorization = `Bearer ${tokenStore.accessToken}`;
      const response = await fetch(`${getBaseUrl()}${path}`, { method: 'POST', headers, body: JSON.stringify(body) });
      if (response.status === 401) {
        const envelope = await response.clone().json().catch(() => null) as ApiEnvelope<unknown> | null;
        if (envelope?.error?.code === 'TOKEN_EXPIRED' && allowRetry && await performRefresh()) return request(false);
        if (envelope?.error) throw new ApiRequestError(401, envelope.error);
      }
      if (!response.ok) {
        const envelope = await response.json().catch(() => null) as ApiEnvelope<unknown> | null;
        throw new ApiRequestError(response.status, envelope?.error ?? { code: 'INTERNAL', message: 'The request could not be completed.' });
      }
      if (!response.body) throw new Error('The server did not provide a streaming response.');
      return response;
    };
    return request(true);
  },
};
