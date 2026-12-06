import { apiClient } from './apiClient';
import type { RepairProposal, RepairProposalDetail } from '../types/api';

export const phase5Service = {
  proposals: (status = '') => apiClient.get<RepairProposal[]>(`/repairs/proposals?page=1&limit=50${status ? `&status=${encodeURIComponent(status)}` : ''}`),
  proposal: (id: string) => apiClient.get<RepairProposalDetail>(`/repairs/proposals/${id}`),
  decide: (id: string, decision: 'approved' | 'rejected', acknowledgedRisks: boolean, note = '') => apiClient.post(`/repairs/proposals/${id}/decision`, { decision, acknowledgedRisks, note: note || undefined }),
};
