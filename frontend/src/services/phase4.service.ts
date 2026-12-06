import { apiClient } from './apiClient';
import type { ChatMessage, ChatSession, DiagnosticDetail, DiagnosticSession, KnowledgeArticle } from '../types/api';

export interface PageResult<T> { items: T[]; page: number; limit: number; total: number }
export interface DiagnosticCreateResult { session: DiagnosticSession; deviceConnectionState: 'online' | 'offline' | 'stale'; statusMessage: string }
export interface ChatSendResult { userMessage: ChatMessage; assistantMessage: ChatMessage & { suggestedDiagnosticSessionId: string | null; suggestedProposalId: string | null } }

function paged<T>(path: string): Promise<T[]> {
  return apiClient.get<T[]>(path);
}

export const phase4Service = {
  diagnosticSessions: (status = '') => paged<DiagnosticSession>(`/diagnostics/sessions?page=1&limit=50${status ? `&status=${encodeURIComponent(status)}` : ''}`),
  diagnosticDetail: (id: string) => apiClient.get<DiagnosticDetail>(`/diagnostics/sessions/${id}`),
  createDiagnostic: (symptomDescription: string, source: 'manual_user_request' | 'chat_escalation' = 'manual_user_request') => apiClient.post<DiagnosticCreateResult>('/diagnostics/sessions', { symptomDescription: symptomDescription || undefined, source }),
  knowledgeArticle: (id: string) => apiClient.get<KnowledgeArticle>(`/knowledge-articles/${id}`),
  chatSessions: () => paged<ChatSession>('/chat/sessions?page=1&limit=50'),
  createChatSession: (title?: string, diagnosticSessionId?: string) => apiClient.post<ChatSession>('/chat/sessions', { title, diagnosticSessionId }),
  chatMessages: (id: string) => paged<ChatMessage>(`/chat/sessions/${id}/messages?page=1&limit=100`),
  sendChatMessage: (id: string, content: string) => apiClient.post<ChatSendResult>(`/chat/sessions/${id}/messages`, { content }),
  streamChatMessage: (id: string, content: string) => apiClient.postEventStream(`/chat/sessions/${id}/messages/stream`, { content }),
  openWorkspaceFile: (searchTaskId: string, path: string) => apiClient.post<{ status: string; result: { openedPath?: string; message?: string } }>('/workspace/open', { searchTaskId, path, approved: true }),
  decideComputerAction: (actionId: string, approved: boolean) => apiClient.post<{ status: 'cancelled' | 'completed' | 'failed'; result: { message?: string; path?: string; command?: string[]; exitCode?: number; output?: string } }>('/workspace/actions/decision', { actionId, approved }),
};
