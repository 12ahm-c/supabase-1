import type {
  ApiEnvelope,
  AuthResponse,
  CollectionScopeResponse,
  CurrentDeviceResponse,
  DashboardResponse,
  LinkRequestResponse,
  MetricSample,
  MetricsHistoryResponse,
  HistoryItem,
  Notification,
  PeriodicReport,
  MeResponse,
  RefreshResponse,
  ChatMessage,
  ChatSession,
  DiagnosticSession,
} from '../types/api';

const MOCK_UNLINKED_NOTICE =
  'لم تربط حاسوبك بعد. افتح التطبيق من حاسوب Windows وثبّت مساعد الفني الذكي لبدء استخدام خدمات التشخيص';

let mockLinked = false;
const mockUser = {
  id: '00000000-0000-4000-8000-000000000001',
  email: 'mock.user@example.com',
  fullName: 'مستخدم تجريبي (MOCK_FIXTURE)',
  createdAt: new Date().toISOString(),
};

const MOCK_FIXTURE_METRIC: MetricSample = {
  id: '00000000-0000-4000-8000-000000000021',
  deviceId: '00000000-0000-4000-8000-000000000010',
  clientRecordId: '00000000-0000-4000-8000-000000000021',
  occurredAt: '2026-12-04T11:55:00.000Z',
  cpuPercent: 24.5,
  ramPercent: 61.2,
  ramUsedMb: 9994,
  ramTotalMb: 16384,
  storageUsedPercent: 72.1,
  storageFreeGb: 142.5,
  batteryPercent: null,
  batteryStatus: 'unavailable',
  temperatureC: null,
  temperatureStatus: 'unavailable',
  connectionState: 'stale',
  isStale: true,
};

const MOCK_FIXTURE_REPORTS: PeriodicReport[] = [{
  id: '00000000-0000-4000-8000-000000000031', deviceId: '00000000-0000-4000-8000-000000000010',
  periodType: 'daily', periodStart: '2026-12-03T00:00:00.000Z', periodEnd: '2026-12-04T00:00:00.000Z',
  healthSummary: 'ملخص تجريبي (MOCK_FIXTURE): تم تسجيل قياسات خلال الفترة.',
  changesSummary: { metricSamples: 12, systemEvents: 0 }, faultsCount: 0, repairsCount: 0, createdAt: '2026-12-04T00:05:00.000Z',
}];
const mockNotifications: Notification[] = [{
  id: '00000000-0000-4000-8000-000000000041', deviceId: '00000000-0000-4000-8000-000000000010',
  severity: 'info', title: 'تنبيه تجريبي (MOCK_FIXTURE)', body: 'هذه رسالة تجريبية للواجهة.',
  reason: 'سبب تجريبي واضح.', source: 'MOCK_FIXTURE', isRead: false, readAt: null, createdAt: '2026-12-04T11:00:00.000Z',
}];
const mockFaultHistory: HistoryItem[] = [{ occurredAt: '2026-12-04T10:00:00.000Z', entryType: 'fault', title: 'حدث تجريبي (MOCK_FIXTURE)', source: 'MOCK_FIXTURE', status: 'warning' }];
const mockSoftwareHistory: HistoryItem[] = [{ occurredAt: '2026-12-04T10:30:00.000Z', category: 'installed_software', title: 'برنامج تجريبي (MOCK_FIXTURE)', status: 'installed' }];
const MOCK_FIXTURE_DIAGNOSTIC: DiagnosticSession = {
  id: '00000000-0000-4000-8000-000000000051', deviceId: '00000000-0000-4000-8000-000000000010',
  status: 'waiting_for_agent', triggerSource: 'manual_user_request', summary: null,
  createdAt: '2026-12-04T11:30:00.000Z', completedAt: null,
};
const mockDiagnosticSessions: DiagnosticSession[] = [];
const mockChatSessions: ChatSession[] = [];
const mockChatMessages = new Map<string, ChatMessage[]>();

function ok<T>(data: T): ApiEnvelope<T> {
  return { success: true, data, error: null, meta: null };
}

function fail(code: string, message: string, fields?: Record<string, string>): ApiEnvelope<never> {
  return { success: false, data: null, error: { code, message, fields }, meta: null };
}

export function resetMockState(linked = false): void {
  mockLinked = linked;
}

export async function handleMockRequest<T>(
  method: string,
  path: string,
  body?: unknown,
): Promise<{ status: number; payload: ApiEnvelope<T> | null }> {
  const cleanPath = path.split('?')[0];

  if (method === 'GET' && cleanPath === '/diagnostics/sessions') {
    return { status: 200, payload: { ...ok(mockDiagnosticSessions), meta: { page: 1, limit: 50, total: mockDiagnosticSessions.length } } as ApiEnvelope<T> };
  }
  if (method === 'POST' && cleanPath === '/diagnostics/sessions') {
    const session = { ...MOCK_FIXTURE_DIAGNOSTIC, id: crypto.randomUUID(), status: mockLinked ? 'undetermined' as const : 'waiting_for_agent' as const, summary: mockLinked ? 'MOCK_FIXTURE: لم يُجرَ فحص؛ لا توجد فحوصات معتمدة في بيانات المحاكاة.' : null };
    mockDiagnosticSessions.unshift(session);
    return { status: mockLinked ? 201 : 202, payload: ok({ session, deviceConnectionState: mockLinked ? 'online' : 'offline', statusMessage: session.summary ?? 'MOCK_FIXTURE: بانتظار اتصال Agent.' }) as ApiEnvelope<T> };
  }
  if (method === 'GET' && cleanPath.startsWith('/diagnostics/sessions/')) {
    const session = mockDiagnosticSessions.find(item => item.id === cleanPath.split('/')[3]);
    return session
      ? { status: 200, payload: ok({ session, findings: [], repairProposals: [] }) as ApiEnvelope<T> }
      : { status: 404, payload: fail('NOT_FOUND', 'Diagnostic session not found.') as ApiEnvelope<T> };
  }
  if (method === 'GET' && cleanPath === '/chat/sessions') {
    return { status: 200, payload: { ...ok(mockChatSessions), meta: { page: 1, limit: 50, total: mockChatSessions.length } } as ApiEnvelope<T> };
  }
  if (method === 'POST' && cleanPath === '/chat/sessions') {
    const req = (body ?? {}) as { title?: string; diagnosticSessionId?: string };
    const now = new Date().toISOString();
    const session: ChatSession = { id: crypto.randomUUID(), deviceId: mockLinked ? MOCK_FIXTURE_METRIC.deviceId : null, title: req.title || 'محادثة تجريبية (MOCK_FIXTURE)', diagnosticSessionId: req.diagnosticSessionId ?? null, createdAt: now, updatedAt: now };
    mockChatSessions.unshift(session); mockChatMessages.set(session.id, []);
    return { status: 201, payload: ok(session) as ApiEnvelope<T> };
  }
  if (/^\/chat\/sessions\/[^/]+\/messages$/.test(cleanPath) && method === 'GET') {
    const id = cleanPath.split('/')[3];
    if (!mockChatMessages.has(id)) return { status: 404, payload: fail('NOT_FOUND', 'Chat session not found.') as ApiEnvelope<T> };
    const items = mockChatMessages.get(id) ?? [];
    return { status: 200, payload: { ...ok(items), meta: { page: 1, limit: 100, total: items.length } } as ApiEnvelope<T> };
  }
  if (/^\/chat\/sessions\/[^/]+\/messages$/.test(cleanPath) && method === 'POST') {
    const id = cleanPath.split('/')[3];
    if (!mockChatMessages.has(id)) return { status: 404, payload: fail('NOT_FOUND', 'Chat session not found.') as ApiEnvelope<T> };
    if (!mockLinked) return { status: 409, payload: fail('DEVICE_NOT_LINKED', 'MOCK_FIXTURE: اربط جهازاً لإرسال الرسالة.') as ApiEnvelope<T> };
    const req = (body ?? {}) as { content?: string };
    const now = new Date().toISOString();
    const userMessage: ChatMessage = { id: crypto.randomUUID(), sessionId: id, role: 'user', content: req.content ?? '', confidenceLevel: null, checkedItems: [], uncheckedItems: [], createdAt: now };
    const assistantMessage: ChatMessage = { id: crypto.randomUUID(), sessionId: id, role: 'assistant', content: 'MOCK_FIXTURE: هذه إجابة للواجهة فقط. لا تتوفر أدلة تشخيصية معتمدة في المحاكاة.', confidenceLevel: 'undetermined', checkedItems: [], uncheckedItems: [], createdAt: new Date(Date.now() + 1).toISOString() };
    mockChatMessages.get(id)?.push(userMessage, assistantMessage);
    return { status: 201, payload: ok({ userMessage, assistantMessage: { ...assistantMessage, suggestedDiagnosticSessionId: null, suggestedProposalId: null } }) as ApiEnvelope<T> };
  }

  if (method === 'GET' && cleanPath === '/dashboard') {
    const data: DashboardResponse = {
      hasLinkedDevice: mockLinked,
      deviceStatus: mockLinked ? {
        deviceId: '00000000-0000-4000-8000-000000000010',
        deviceName: 'DESKTOP-MOCK-FIXTURE',
        connectionState: 'stale',
        isStale: true,
        lastSeenAt: '2026-12-04T11:50:00.000Z',
        lastSyncAt: '2026-12-04T11:48:00.000Z',
        overallHealth: 'unknown',
      } : null,
      latestMetrics: mockLinked ? MOCK_FIXTURE_METRIC : null,
      activeIssuesCount: 0,
      unreadAlertsCount: mockNotifications.filter(n => !n.isRead).length,
      recentAlerts: [],
      recentDiagnostics: [],
      recentRepairs: [],
      pendingApprovalsCount: 0,
    };
    return { status: 200, payload: ok(data) as ApiEnvelope<T> };
  }

  if (method === 'GET' && cleanPath === '/repairs/proposals') {
    return { status: 200, payload: { ...ok([]), meta: { page: 1, limit: 50, total: 0 } } as ApiEnvelope<T> };
  }
  if (method === 'GET' && /^\/repairs\/proposals\/[^/]+$/.test(cleanPath)) {
    return { status: 404, payload: fail('NOT_FOUND', 'No MOCK_FIXTURE repair proposal is configured.') as ApiEnvelope<T> };
  }
  if (method === 'POST' && /^\/repairs\/proposals\/[^/]+\/decision$/.test(cleanPath)) {
    return { status: 422, payload: fail('INVALID_REPAIR_ACTION', 'MOCK_FIXTURE: no approved repair actions are configured.') as ApiEnvelope<T> };
  }

  if (method === 'GET' && cleanPath === '/metrics/latest') {
    return { status: 200, payload: ok(MOCK_FIXTURE_METRIC) as ApiEnvelope<T> };
  }

  if (method === 'GET' && cleanPath === '/history/faults-repairs') {
    return { status: 200, payload: ok(mockLinked ? mockFaultHistory : []) as ApiEnvelope<T> };
  }
  if (method === 'GET' && cleanPath === '/history/software-updates') {
    return { status: 200, payload: ok(mockLinked ? mockSoftwareHistory : []) as ApiEnvelope<T> };
  }
  if (method === 'GET' && cleanPath === '/reports') {
    const period = new URLSearchParams(path.split('?')[1] ?? '').get('periodType');
    const reports = MOCK_FIXTURE_REPORTS.filter(report => !period || report.periodType === period);
    return { status: 200, payload: ok(mockLinked ? reports : []) as ApiEnvelope<T> };
  }
  if (method === 'GET' && /^\/reports\/[^/]+$/.test(cleanPath)) {
    const report = MOCK_FIXTURE_REPORTS.find(item => item.id === cleanPath.split('/')[2]);
    return report
      ? { status: 200, payload: ok(report) as ApiEnvelope<T> }
      : { status: 404, payload: fail('NOT_FOUND', 'Report not found.') as ApiEnvelope<T> };
  }
  if (method === 'GET' && cleanPath === '/notifications') {
    const params = new URLSearchParams(path.split('?')[1] ?? '');
    const unreadOnly = params.get('unreadOnly') === 'true';
    const severity = params.get('severity');
    const alerts = mockNotifications.filter(n => (!unreadOnly || !n.isRead) && (!severity || n.severity === severity));
    return { status: 200, payload: { ...ok(mockLinked ? alerts : []), meta: { page: 1, limit: 50, total: mockLinked ? alerts.length : 0, unreadCount: mockLinked ? mockNotifications.filter(n => !n.isRead).length : 0 } } as ApiEnvelope<T> };
  }
  if (method === 'PATCH' && cleanPath === '/notifications/read-all') {
    const count = mockNotifications.filter(n => !n.isRead).length;
    mockNotifications.forEach(n => { n.isRead = true; n.readAt = new Date().toISOString(); });
    return { status: 200, payload: ok({ updatedCount: count }) as ApiEnvelope<T> };
  }
  if (method === 'PATCH' && cleanPath.startsWith('/notifications/') && cleanPath.endsWith('/read')) {
    const id = cleanPath.split('/')[2];
    const notification = mockNotifications.find(n => n.id === id);
    if (!notification) return { status: 404, payload: fail('NOT_FOUND', 'Notification not found.') as ApiEnvelope<T> };
    notification.isRead = true; notification.readAt = new Date().toISOString();
    return { status: 200, payload: ok({ id, isRead: true, readAt: notification.readAt }) as ApiEnvelope<T> };
  }
  if (method === 'DELETE' && cleanPath === '/privacy/device-data') {
    const req = (body ?? {}) as { confirmDeletion?: boolean };
    if (req.confirmDeletion !== true) return { status: 400, payload: fail('VALIDATION_ERROR', 'Explicit confirmation is required.') as ApiEnvelope<T> };
    return { status: 200, payload: ok({ deleted: true, deletedAt: new Date().toISOString() }) as ApiEnvelope<T> };
  }
  if (method === 'POST' && cleanPath === '/devices/current/credentials/revoke') {
    return { status: 200, payload: ok({ credentialsRevoked: true }) as ApiEnvelope<T> };
  }
  if (method === 'DELETE' && cleanPath === '/devices/current') {
    mockLinked = false;
    return { status: 204, payload: null };
  }

  if (method === 'GET' && cleanPath === '/metrics/history') {
    const data: MetricsHistoryResponse = {
      samples: [MOCK_FIXTURE_METRIC],
      trendSummary: {
        cpuAvgPercent: 24.5,
        ramAvgPercent: 61.2,
        storageFreeMinGb: 142.5,
        transientSpikesFiltered: false,
      },
    };
    return {
      status: 200,
      payload: { ...ok(data), meta: { page: 1, limit: 50, total: 1 } } as ApiEnvelope<T>,
    };
  }

  if (method === 'POST' && cleanPath === '/auth/register') {
    const req = (body ?? {}) as { email?: string; fullName?: string };
    mockLinked = false;
    const data: AuthResponse = {
      user: { ...mockUser, email: req.email ?? mockUser.email, fullName: req.fullName ?? null },
      linkedDevice: null,
      accessToken: 'mock_access_token',
      refreshToken: 'mock_refresh_token',
      accessTokenExpiresAt: new Date(Date.now() + 3600_000).toISOString(),
    };
    return { status: 201, payload: ok(data) as ApiEnvelope<T> };
  }

  if (method === 'POST' && cleanPath === '/auth/login') {
    const req = (body ?? {}) as { email?: string };
    const data: AuthResponse = {
      user: { ...mockUser, email: req.email ?? mockUser.email },
      linkedDevice: null,
      accessToken: 'mock_access_token',
      refreshToken: 'mock_refresh_token',
      accessTokenExpiresAt: new Date(Date.now() + 3600_000).toISOString(),
    };
    return { status: 200, payload: ok(data) as ApiEnvelope<T> };
  }

  if (method === 'POST' && cleanPath === '/auth/refresh') {
    const data: RefreshResponse = {
      accessToken: 'mock_access_token_refreshed',
      refreshToken: 'mock_refresh_token_refreshed',
      accessTokenExpiresAt: new Date(Date.now() + 3600_000).toISOString(),
    };
    return { status: 200, payload: ok(data) as ApiEnvelope<T> };
  }

  if (method === 'POST' && cleanPath === '/auth/logout') {
    return { status: 204, payload: null };
  }

  if (method === 'GET' && cleanPath === '/auth/me') {
    const data: MeResponse = {
      user: mockUser,
      linkedDevice: null,
    };
    return { status: 200, payload: ok(data) as ApiEnvelope<T> };
  }

  if (method === 'GET' && cleanPath === '/devices/current') {
    const data: CurrentDeviceResponse = mockLinked
      ? {
          hasLinkedDevice: true,
          device: {
            id: '00000000-0000-4000-8000-000000000010',
            userId: mockUser.id,
            deviceName: 'DESKTOP-MOCK-FIXTURE',
            osName: 'Windows 11',
            osVersion: '24H2',
            architecture: 'x64',
            agentVersion: '1.0.0',
            connectionState: 'offline',
            lastSeenAt: null,
            lastSyncAt: null,
            linkedAt: new Date().toISOString(),
          },
          unlinkedNotice: null,
        }
      : {
          hasLinkedDevice: false,
          device: null,
          unlinkedNotice: MOCK_UNLINKED_NOTICE,
        };
    return { status: 200, payload: ok(data) as ApiEnvelope<T> };
  }

  if (method === 'POST' && cleanPath === '/devices/link-requests') {
    const req = (body ?? {}) as { userConsentConfirmed?: boolean };
    if (!req.userConsentConfirmed) {
      return {
        status: 400,
        payload: fail('VALIDATION_ERROR', 'يجب تأكيد الموافقة الصريحة.', {
          userConsentConfirmed: 'مطلوب',
        }) as ApiEnvelope<T>,
      };
    }
    const data: LinkRequestResponse = {
      linkingCode: 'MOCK-1234',
      expiresAt: new Date(Date.now() + 15 * 60_000).toISOString(),
      dataCollectionSummary: [
        'قياسات الأداء الدورية (CPU، RAM، التخزين، البطارية، الحرارة عند توفرها)',
        'أحداث Windows وسجلات الأخطاء ذات الصلة',
        'البرامج المثبتة أو المحذوفة وتحديثات النظام والتعريفات ضمن النطاق المعتمد',
      ],
    };
    return { status: 201, payload: ok(data) as ApiEnvelope<T> };
  }

  if (method === 'GET' && cleanPath === '/privacy/collection-scope') {
    const data: CollectionScopeResponse = {
      collectedCategories: [
        {
          category: 'performance_metrics',
          purpose: 'مراقبة حالة CPU وRAM والتخزين والبطارية والحرارة واكتشاف التدهور',
        },
        {
          category: 'system_events',
          purpose: 'رصد أعطال Windows وسجلات الأخطاء ذات الصلة',
        },
        {
          category: 'software_and_updates',
          purpose: 'توثيق تغيرات البرامج وتحديثات النظام والتعريفات المؤثرة على الاستقرار',
        },
      ],
      excludedData: [
        'محتويات الملفات الشخصية للمستخدم',
        'كلمات المرور',
        'الملفات المرفوعة دون وظيفة مستقلة وموافقة صريحة',
      ],
      retentionPolicy: 'تخضع لحسم سياسة الاحتفاظ المعتمدة (انظر Open Question 6)',
    };
    return { status: 200, payload: ok(data) as ApiEnvelope<T> };
  }

  return {
    status: 404,
    payload: fail('NOT_FOUND', `Mock route not found: ${method} ${cleanPath}`) as ApiEnvelope<T>,
  };
}
