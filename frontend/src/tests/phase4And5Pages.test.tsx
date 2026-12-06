import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter, Route, Routes } from 'react-router-dom';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { DiagnosticsPage } from '../pages/DiagnosticsPage';
import { ChatPage } from '../pages/ChatPage';
import { RepairsPage } from '../pages/RepairsPage';
import { phase4Service } from '../services/phase4.service';
import { phase5Service } from '../services/phase5.service';
import type { DiagnosticDetail, DiagnosticSession, RepairProposalDetail } from '../types/api';
import { AuthProvider } from '../store/AuthContext';

const baseSession: DiagnosticSession = {
  id: 'session-1', deviceId: 'device-1', status: 'waiting_for_agent', triggerSource: 'manual_user_request',
  summary: 'No diagnostic has run yet.', createdAt: '2026-12-04T10:00:00Z', completedAt: null,
};
const detail: DiagnosticDetail = { session: baseSession, findings: [], checkResults: [], repairProposals: [] };
const proposalDetail: RepairProposalDetail = {
  proposal: { id: 'proposal-1', deviceId: 'device-1', sessionId: 'session-1', findingId: null, actionKey: 'MOCK_FIXTURE', title: 'Example suggestion', whatWillChange: 'Example change', whyProposed: 'Example reason', risksAndSideEffects: 'Example risks', status: 'pending_approval', createdAt: '2026-12-04T10:00:00Z' },
  approval: null, execution: null,
};

function renderRoute(path: string, page: React.ReactNode) {
  return render(<AuthProvider><MemoryRouter initialEntries={[path]}><Routes><Route path="/diagnostics" element={<DiagnosticsPage />} /><Route path="/diagnostics/:sessionId" element={<DiagnosticsPage />} /><Route path="/chat" element={<ChatPage />} /><Route path="/chat/:sessionId" element={<ChatPage />} /><Route path="/repairs" element={<RepairsPage />} /><Route path="/repairs/:proposalId" element={<RepairsPage />} /></Routes>{page}</MemoryRouter></AuthProvider>);
}

describe('Phase 4 and 5 pages', () => {
  beforeEach(() => vi.restoreAllMocks());

  it('shows an honest waiting state for a diagnostic request', async () => {
    vi.spyOn(phase4Service, 'diagnosticDetail').mockResolvedValue(detail);
    vi.spyOn(phase4Service, 'createDiagnostic').mockResolvedValue({ session: baseSession, deviceConnectionState: 'offline', statusMessage: baseSession.summary! });
    vi.spyOn(phase4Service, 'diagnosticSessions').mockResolvedValue([]);
    const user = userEvent.setup();
    renderRoute('/diagnostics', null);
    await user.type(screen.getByLabelText('What should the technician look into? Optional'), 'Fixture symptom');
    await user.click(screen.getByRole('button', { name: 'Start check' }));
    expect(await screen.findByText(/Your computer is offline. The check will start/)).toBeInTheDocument();
    expect(screen.getByText(/No diagnostic has run yet/)).toBeInTheDocument();
  });

  it('shows provider failure clearly and does not invent an assistant answer', async () => {
    vi.spyOn(phase4Service, 'chatMessages').mockResolvedValue([]);
    vi.spyOn(phase4Service, 'sendChatMessage').mockRejectedValue(new Error('AI unavailable'));
    renderRoute('/chat/session-1', null);
    await userEvent.type(await screen.findByLabelText('Describe your issue'), 'What happened?');
    await userEvent.click(screen.getByRole('button', { name: 'Send message' }));
    expect(await screen.findByRole('alert')).toHaveTextContent('AI unavailable');
  });

  it('keeps repair approval disabled until risks are acknowledged', async () => {
    vi.spyOn(phase5Service, 'proposal').mockResolvedValue(proposalDetail);
    vi.spyOn(phase5Service, 'decide').mockResolvedValue({});
    renderRoute('/repairs/proposal-1', null);
    const approve = await screen.findByRole('button', { name: 'Approve suggestion' });
    expect(approve).toBeDisabled();
    await userEvent.click(screen.getByLabelText(/I have reviewed the risks/));
    expect(approve).toBeEnabled();
  });

  it('does not show fabricated repair proposals when the approved catalog is empty', async () => {
    vi.spyOn(phase5Service, 'proposals').mockResolvedValue([]);
    renderRoute('/repairs', null);
    expect(await screen.findByText('There are no repair suggestions to review.')).toBeInTheDocument();
    expect(screen.getByText(/never applied without your explicit approval/)).toBeInTheDocument();
  });
});
