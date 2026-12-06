import { apiClient } from './apiClient';
import type { DashboardResponse, HistoryItem, MetricsHistoryResponse, MetricSample, Notification, PeriodicReport } from '../types/api';

export const phase3Service = {
  dashboard: () => apiClient.get<DashboardResponse>('/dashboard'),
  latestMetric: () => apiClient.get<MetricSample>('/metrics/latest'),
  metricHistory: (page = 1, from?: string, to?: string) => {
    const params = new URLSearchParams({ page: String(page), limit: '50' });
    if (from) params.set('from', from);
    if (to) params.set('to', to);
    return apiClient.get<MetricsHistoryResponse>(`/metrics/history?${params.toString()}`);
  },
  faultsRepairs: (page = 1, entryType = 'all', from?: string, to?: string) => {
    const params = new URLSearchParams({ page: String(page), limit: '20', entryType });
    if (from) params.set('from', from);
    if (to) params.set('to', to);
    return apiClient.get<HistoryItem[]>(`/history/faults-repairs?${params.toString()}`);
  },
  softwareHistory: (page = 1, category = 'all', search = '', from?: string, to?: string) => {
    const params = new URLSearchParams({ page: String(page), limit: '20', category });
    if (search) params.set('search', search);
    if (from) params.set('from', from);
    if (to) params.set('to', to);
    return apiClient.get<HistoryItem[]>(`/history/software-updates?${params.toString()}`);
  },
  reports: (periodType = '') => apiClient.get<PeriodicReport[]>(`/reports?page=1&limit=50${periodType ? `&periodType=${periodType}` : ''}`),
  notifications: (unreadOnly = false, severity = '') => apiClient.get<Notification[]>(`/notifications?page=1&limit=50&unreadOnly=${unreadOnly}${severity ? `&severity=${severity}` : ''}`),
  markRead: (id: string) => apiClient.patch<{ id: string; isRead: boolean; readAt: string }>(`/notifications/${id}/read`),
  markAllRead: () => apiClient.patch<{ updatedCount: number }>('/notifications/read-all'),
  collectionScope: () => apiClient.get<{ collectedCategories: { category: string; purpose: string }[]; excludedData: string[]; retentionPolicy: string }>('/privacy/collection-scope'),
  revokeCredentials: () => apiClient.post<{ credentialsRevoked: boolean }>('/devices/current/credentials/revoke'),
  unlink: () => apiClient.delete<void>('/devices/current'),
  deleteDeviceData: () => apiClient.delete<{ deleted: boolean; deletedAt: string }>('/privacy/device-data', { confirmDeletion: true }),
};
