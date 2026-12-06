import { apiClient } from './apiClient';
import type { CollectionScopeResponse } from '../types/api';

export const privacyService = {
  getCollectionScope(): Promise<CollectionScopeResponse> {
    return apiClient.get<CollectionScopeResponse>('/privacy/collection-scope');
  },
};
