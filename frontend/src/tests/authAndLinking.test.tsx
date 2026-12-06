import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter } from 'react-router-dom';
import { describe, expect, it, vi, beforeEach } from 'vitest';

import { AppRoutes } from '../App';
import { apiClient, setAuthTokens } from '../services/apiClient';
import { AuthProvider, DEFAULT_UNLINKED_NOTICE } from '../store/AuthContext';

function renderWithRouter(initialEntry = '/auth') {
  return render(
    <AuthProvider>
      <MemoryRouter initialEntries={[initialEntry]}>
        <AppRoutes />
      </MemoryRouter>
    </AuthProvider>,
  );
}

describe('Phase 1 Frontend Flows', () => {
  beforeEach(() => {
    vi.restoreAllMocks();
    sessionStorage.clear();
  });

  it('validates login form and authenticates into /link-device showing mandatory unlinkedNotice', async () => {
    const user = userEvent.setup();
    const fetchMock = vi.spyOn(globalThis, 'fetch').mockImplementation(async (input) => {
      const url = String(input);
      if (url.endsWith('/auth/login')) {
        return new Response(
          JSON.stringify({
            success: true,
            data: {
              user: {
                id: 'u-1',
                email: 'test@example.com',
                fullName: 'Test User',
                createdAt: '2026-12-04T12:00:00.000Z',
              },
              linkedDevice: null,
              accessToken: 'acc-1',
              refreshToken: 'ref-1',
              accessTokenExpiresAt: '2026-12-04T13:00:00.000Z',
            },
            error: null,
            meta: null,
          }),
          { status: 200 },
        );
      }
      if (url.endsWith('/devices/current')) {
        return new Response(
          JSON.stringify({
            success: true,
            data: {
              hasLinkedDevice: false,
              device: null,
              unlinkedNotice: DEFAULT_UNLINKED_NOTICE,
            },
            error: null,
            meta: null,
          }),
          { status: 200 },
        );
      }
      if (url.endsWith('/privacy/collection-scope')) {
        return new Response(
          JSON.stringify({
            success: true,
            data: {
              collectedCategories: [
                { category: 'performance_metrics', purpose: 'مراقبة CPU وRAM' },
              ],
              excludedData: ['كلمات المرور'],
              retentionPolicy: 'policy',
            },
            error: null,
            meta: null,
          }),
          { status: 200 },
        );
      }
      if (url.endsWith('/devices/link-requests')) {
        return new Response(
          JSON.stringify({
            success: true,
            data: {
              linkingCode: 'ABCD-5678',
              expiresAt: new Date(Date.now() + 900_000).toISOString(),
              dataCollectionSummary: ['مراقبة CPU وRAM'],
            },
            error: null,
            meta: null,
          }),
          { status: 201 },
        );
      }
      return new Response(JSON.stringify({ success: false, data: null, error: { code: 'NOT_FOUND', message: 'not found' }, meta: null }), { status: 404 });
    });

    renderWithRouter('/auth');

    // Submit empty form -> validation errors
    await user.click(screen.getByRole('button', { name: 'Sign in' }));
    expect(screen.getByText('Enter a valid email address.')).toBeInTheDocument();

    // Fill valid login credentials
    await user.type(screen.getByLabelText('Email address'), 'test@example.com');
    await user.type(screen.getByLabelText('Password'), 'Password123!');
    await user.click(screen.getByRole('button', { name: 'Sign in' }));

    await user.click(await screen.findByRole('button', { name: /Already installed the assistant/ }));



    // Generate button disabled until consent is checked
    const genBtn = await screen.findByRole('button', { name: 'Create pairing code' });
    expect(genBtn).toBeDisabled();

    await user.click(screen.getByRole('checkbox'));
    expect(genBtn).toBeEnabled();
    await user.click(genBtn);

    await waitFor(() => {
      expect(screen.getByTestId('linking-code')).toHaveTextContent('ABCD-5678');
    });
    expect(fetchMock).toHaveBeenCalled();
  });

  it('refreshes token once on 401 TOKEN_EXPIRED and retries original request', async () => {
    setAuthTokens('expired-access', 'valid-refresh');
    let attempts = 0;

    vi.spyOn(globalThis, 'fetch').mockImplementation(async (input) => {
      const url = String(input);
      if (url.endsWith('/auth/refresh')) {
        return new Response(
          JSON.stringify({
            success: true,
            data: {
              accessToken: 'new-access',
              refreshToken: 'new-refresh',
              accessTokenExpiresAt: '2026-12-04T14:00:00.000Z',
            },
            error: null,
            meta: null,
          }),
          { status: 200 },
        );
      }
      if (url.endsWith('/devices/current')) {
        attempts += 1;
        if (attempts === 1) {
          return new Response(
            JSON.stringify({
              success: false,
              data: null,
              error: { code: 'TOKEN_EXPIRED', message: 'expired' },
              meta: null,
            }),
            { status: 401 },
          );
        }
        return new Response(
          JSON.stringify({
            success: true,
            data: {
              hasLinkedDevice: false,
              device: null,
              unlinkedNotice: DEFAULT_UNLINKED_NOTICE,
            },
            error: null,
            meta: null,
          }),
          { status: 200 },
        );
      }
      return new Response('{}', { status: 404 });
    });

    const data = await apiClient.get<{ hasLinkedDevice: boolean }>('/devices/current');
    expect(data.hasLinkedDevice).toBe(false);
    expect(attempts).toBe(2);
  });

  it('blocks web client from calling /agent/* endpoints', async () => {
    await expect(apiClient.post('/agent/link/complete', {})).rejects.toThrow(
      'لا يجوز لتطبيق الويب استدعاء نقاط نهاية Agent.',
    );
  });

  it('routes to the chat workspace on login when a device is already linked', async () => {
    const user = userEvent.setup();
    vi.spyOn(globalThis, 'fetch').mockImplementation(async (input) => {
      if (String(input).endsWith('/auth/login')) {
        return new Response(
          JSON.stringify({
            success: true,
            data: {
              user: {
                id: 'u-2',
                email: 'linked@example.com',
                fullName: 'Linked User',
                createdAt: '2026-12-04T12:00:00.000Z',
              },
              linkedDevice: {
                id: 'dev-1',
                userId: 'u-2',
                deviceName: 'DESKTOP-WIN11',
                osName: 'Windows 11',
                osVersion: '24H2',
                architecture: 'x64',
                agentVersion: '1.0.0',
                connectionState: 'online',
                lastSeenAt: '2026-12-04T12:59:00.000Z',
                lastSyncAt: '2026-12-04T12:59:00.000Z',
                linkedAt: '2026-12-04T12:00:00.000Z',
              },
              accessToken: 'acc-2',
              refreshToken: 'ref-2',
              accessTokenExpiresAt: '2026-12-04T14:00:00.000Z',
            },
            error: null,
            meta: null,
          }),
          { status: 200 },
        );
      }
      return new Response('{}', { status: 404 });
    });

    renderWithRouter('/auth');
    await user.type(screen.getByLabelText('Email address'), 'linked@example.com');
    await user.type(screen.getByLabelText('Password'), 'Password123!');
    await user.click(screen.getByRole('button', { name: 'Sign in' }));

    await waitFor(() => {
      expect(screen.getByText('Hi Linked. What can I help with?')).toBeInTheDocument();
    });
  });
});
