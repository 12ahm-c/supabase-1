import { useCallback, useEffect, useState } from 'react';
import { Link, useNavigate, useParams } from 'react-router-dom';
import { AsyncStateWrapper } from '../components/AsyncStateWrapper';
import { phase5Service } from '../services/phase5.service';
import type { RepairProposal, RepairProposalDetail } from '../types/api';

const labels: Record<RepairProposal['status'], string> = {
  pending_approval: 'Awaiting your decision',
  approved: 'Approved',
  rejected: 'Declined',
  queued_for_agent: 'Waiting for assistant',
  executing: 'In progress',
  completed: 'Completed',
  failed: 'Could not complete',
};

export function RepairsPage() {
  const { proposalId } = useParams();
  const navigate = useNavigate();
  const [proposals, setProposals] = useState<RepairProposal[]>([]);
  const [detail, setDetail] = useState<RepairProposalDetail | null>(null);
  const [acknowledged, setAcknowledged] = useState(false);
  const [note, setNote] = useState('');
  const [busy, setBusy] = useState(false);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const loadList = useCallback(async () => {
    setLoading(true);
    try { setProposals(await phase5Service.proposals()); setError(null); }
    catch (e) { setError(e instanceof Error ? e.message : 'Could not load repair suggestions.'); }
    finally { setLoading(false); }
  }, []);
  const loadDetail = useCallback(async () => {
    if (!proposalId) return;
    setLoading(true);
    try { setDetail(await phase5Service.proposal(proposalId)); setError(null); }
    catch (e) { setError(e instanceof Error ? e.message : 'Could not load this suggestion.'); }
    finally { setLoading(false); }
  }, [proposalId]);
  useEffect(() => { setLoading(true); if (proposalId) void loadDetail(); else void loadList(); }, [proposalId, loadDetail, loadList]);

  useEffect(() => {
    const executionStatus = detail?.execution?.status;
    if (!proposalId || !executionStatus || !['waiting_for_agent', 'queued', 'executing'].includes(executionStatus)) return;
    const interval = Number(import.meta.env.VITE_STATUS_POLL_INTERVAL_MS) || 60_000;
    const timer = window.setInterval(() => void loadDetail(), interval);
    return () => window.clearInterval(timer);
  }, [proposalId, detail?.execution?.status, loadDetail]);

  const decide = async (decision: 'approved' | 'rejected') => {
    if (!detail) return;
    setBusy(true); setError(null);
    try {
      await phase5Service.decide(detail.proposal.id, decision, decision === 'approved' && acknowledged, note);
      await loadDetail();
    } catch (e) { setError(e instanceof Error ? e.message : 'Could not record your decision.'); }
    finally { setBusy(false); }
  };

  if (!proposalId) return <section className="repairs-page">
    <div className="feature-heading"><div><span className="feature-kicker">YOUR COMPUTER</span><h1>Repair suggestions</h1><p>Review each suggested change before deciding what to do.</p></div><button className="soft-action" onClick={() => void loadList()}>Refresh</button></div>
    {error && <div className="alert alert-error" role="alert">{error}</div>}
    <AsyncStateWrapper isLoading={loading} error={null} isEmpty={proposals.length === 0} emptyMessage="There are no repair suggestions to review." onRetry={() => void loadList()}>
      <div className="session-list repair-list">{proposals.map((proposal) => <article className="card repair-card" key={proposal.id}>
        <div className="page-heading"><h2>{proposal.title}</h2><span className={`badge badge-${proposal.status === 'pending_approval' ? 'stale' : proposal.status === 'completed' ? 'online' : 'offline'}`}>{labels[proposal.status]}</span></div>
        <p>{proposal.whyProposed}</p><Link className="soft-action" to={`/repairs/${proposal.id}`}>Review details</Link>
      </article>)}</div>
    </AsyncStateWrapper>
    <div className="alert alert-info" role="status">Suggested changes are never applied without your explicit approval.</div>
  </section>;

  return <section className="repairs-page">
    <div className="feature-heading"><div><span className="feature-kicker">REVIEW BEFORE ACTION</span><h1>Repair suggestion</h1><p>Review the scope and potential risks before making a decision.</p></div><button className="soft-action" onClick={() => navigate('/repairs')}>All suggestions</button></div>
    {error && <div className="alert alert-error" role="alert">{error}</div>}
    <AsyncStateWrapper isLoading={loading} error={null} isEmpty={!detail} emptyMessage="This suggestion is unavailable or does not belong to your account." onRetry={() => void loadDetail()}>
      {detail && <article className="card repair-detail">
        <div className="page-heading"><h2>{detail.proposal.title}</h2><span className="badge badge-stale">{labels[detail.proposal.status]}</span></div>
        <dl className="repair-facts"><div><dt>Action</dt><dd>{detail.proposal.actionKey}</dd></div><div><dt>Why it was suggested</dt><dd>{detail.proposal.whyProposed}</dd></div></dl>
        <h3>What will change</h3><p>{detail.proposal.whatWillChange}</p>
        <h3>Risks and possible effects</h3><p>{detail.proposal.risksAndSideEffects}</p>
        {detail.execution && <div className="repair-progress" role="status"><h3>Execution and verification</h3><p>{detail.execution.status}: {detail.execution.verificationStatus}</p>{detail.execution.errorMessage && <p>{detail.execution.errorMessage}</p>}
          <div className="diagnostic-check-lists"><div><h4>Before</h4><pre>{JSON.stringify(detail.execution.beforeState, null, 2) ?? 'No data available'}</pre></div><div><h4>After</h4><pre>{JSON.stringify(detail.execution.afterState, null, 2) ?? 'No data available'}</pre></div></div>
        </div>}
        {detail.proposal.status === 'pending_approval' && <div className="repair-decision">
          <label className="consent-label"><input type="checkbox" checked={acknowledged} onChange={(event) => setAcknowledged(event.target.checked)} /> I have reviewed the risks and possible effects.</label>
          <label htmlFor="repair-note">Optional note</label><textarea id="repair-note" className="form-input" maxLength={500} value={note} onChange={(event) => setNote(event.target.value)} />
          <div className="settings-actions"><button className="btn btn-primary" disabled={busy || !acknowledged} onClick={() => void decide('approved')}>{busy ? 'Saving...' : 'Approve suggestion'}</button><button className="btn btn-danger" disabled={busy} onClick={() => void decide('rejected')}>Decline suggestion</button></div>
        </div>}
        {detail.approval && <p className="repair-decision-record">Decision recorded: {detail.approval.decision} · {new Intl.DateTimeFormat('en', { dateStyle: 'medium', timeStyle: 'short' }).format(new Date(detail.approval.decidedAt))}</p>}
      </article>}
    </AsyncStateWrapper>
  </section>;
}
