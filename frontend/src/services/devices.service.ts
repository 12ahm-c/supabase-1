import { apiClient } from './apiClient';
import type { CurrentDeviceResponse, LinkRequestResponse } from '../types/api';

export const devicesService = {
  getCurrent(): Promise<CurrentDeviceResponse> {
    return apiClient.get<CurrentDeviceResponse>('/devices/current');
  },

  createLinkRequest(userConsentConfirmed: boolean): Promise<LinkRequestResponse> {
    return apiClient.post<LinkRequestResponse>('/devices/link-requests', {
      userConsentConfirmed,
    });
  },

  revokeCredentials(): Promise<{ credentialsRevoked: boolean }> {
    return apiClient.post('/devices/current/credentials/revoke');
  },

  unlink(): Promise<void> {
    return apiClient.delete('/devices/current');
  },
};
