import { useCallback, useEffect, useState, type FormEvent } from 'react';
import { Link, useNavigate, useParams } from 'react-router-dom';
import { AsyncStateWrapper } from '../components/AsyncStateWrapper';
import { phase4Service } from '../services/phase4.service';
import type { DiagnosticCheckResult, DiagnosticDetail, DiagnosticSession, KnowledgeArticle } from '../types/api';

const statusLabels: Record<DiagnosticSession['status'], string> = {
  waiting_for_agent: 'Waiting for computer',
  running: 'Checking',
  needs_more_checks: 'More checks needed',
  completed: 'Completed',
  undetermined: 'Undetermined',
  failed: 'Could not complete',
};

export function DiagnosticsPage() {
  const { sessionId } = useParams();
  const navigate = useNavigate();
  const [sessions, setSessions] = useState<DiagnosticSession[]>([]);
  const [detail, setDetail] = useState<DiagnosticDetail | null>(null);
  const [symptom, setSymptom] = useState('');
  const [filter, setFilter] = useState('');
  const [article, setArticle] = useState<KnowledgeArticle | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);

  const loadList = useCallback(async () => {
    setLoading(true);
    try { setSessions(await phase4Service.diagnosticSessions(filter)); setError(null); }
    catch (e) { setError(e instanceof Error ? e.message : 'Could not load checks.'); }
    finally { setLoading(false); }
  }, [filter]);
  const loadDetail = useCallback(async () => {
    if (!sessionId) return;
    try { setDetail(await phase4Service.diagnosticDetail(sessionId)); setError(null); }
    catch (e) { setError(e instanceof Error ? e.message : 'Could not load check details.'); }
    finally { setLoading(false); }
  }, [sessionId]);

  useEffect(() => { setLoading(true); if (sessionId) void loadDetail(); else void loadList(); }, [sessionId, loadDetail, loadList]);
  useEffect(() => {
    if (!sessionId || !detail || !['waiting_for_agent', 'running'].includes(detail.session.status)) return;
    const interval = Number(import.meta.env.VITE_STATUS_POLL_INTERVAL_MS) || 60_000;
    const timer = window.setInterval(() => void loadDetail(), interval);
    return () => window.clearInterval(timer);
  }, [sessionId, detail?.session.status, loadDetail]);

  const create = async (event: FormEvent) => {
    event.preventDefault(); setSubmitting(true); setError(null);
    try {
      const result = await phase4Service.createDiagnostic(symptom);
      setSymptom(''); navigate(`/diagnostics/${result.session.id}`);
    } catch (e) { setError(e instanceof Error ? e.message : 'Could not start a check.'); }
    finally { setSubmitting(false); }
  };
  const openArticle = async (id: string) => {
    try { setArticle(await phase4Service.knowledgeArticle(id)); setError(null); }
    catch (e) { setError(e instanceof Error ? e.message : 'Could not load this guide.'); }
  };

  const renderCheckResult = (result: DiagnosticCheckResult) => {
    const data = result.rawFindings;
    const ram = data.ram && typeof data.ram === 'object' ? data.ram as Record<string, unknown> : {};
    const storage = data.storage && typeof data.storage === 'object' ? data.storage as Record<string, unknown> : {};
    const battery = data.battery && typeof data.battery === 'object' ? data.battery as Record<string, unknown> : {};
    const temperature = data.temperature && typeof data.temperature === 'object' ? data.temperature as Record<string, unknown> : {};
    const cpu = Array.isArray(data.topCpuProcesses) ? data.topCpuProcesses as Array<Record<string, unknown>> : [];
    const memory = Array.isArray(data.topMemoryProcesses) ? data.topMemoryProcesses as Array<Record<string, unknown>> : [];
    const uptime = typeof data.uptimeSeconds === 'number' ? `${Math.floor(data.uptimeSeconds / 86400)}d ${Math.floor((data.uptimeSeconds % 86400) / 3600)}h` : 'Unavailable';
    return <article className="card check-finding" key={result.id}>
      <div className="check-finding-heading"><div><span className={`check-classification status-${result.status}`}>{result.status.replaceAll('_', ' ')}</span><h2>Computer snapshot</h2></div>{result.observedAt && <time>{new Intl.DateTimeFormat('en', { dateStyle: 'medium', timeStyle: 'short' }).format(new Date(result.observedAt))}</time>}</div>
      {result.errorMessage && <p>{result.errorMessage}</p>}
      {result.status === 'completed' && <>
        <div className="metric-grid">
          <article className="metric-card"><span>CPU</span><strong>{typeof data.cpuPercent === 'number' ? `${data.cpuPercent}%` : 'Unavailable'}</strong></article>
          <article className="metric-card"><span>Memory</span><strong>{typeof ram.percent === 'number' ? `${ram.percent}%` : 'Unavailable'}</strong><small>{typeof ram.usedMb === 'number' && typeof ram.totalMb === 'number' ? `${ram.usedMb} / ${ram.totalMb} MB` : ''}</small></article>
          <article className="metric-card"><span>Storage</span><strong>{typeof storage.usedPercent === 'number' ? `${storage.usedPercent}% used` : 'Unavailable'}</strong><small>{typeof storage.freeGb === 'number' ? `${storage.freeGb} GB free` : ''}</small></article>
          <article className="metric-card"><span>Battery</span><strong>{typeof battery.percent === 'number' ? `${battery.percent}%` : 'Unavailable'}</strong></article>
          <article className="metric-card"><span>Temperature</span><strong>{typeof temperature.celsius === 'number' ? `${temperature.celsius}°C` : 'Unavailable'}</strong></article>
          <article className="metric-card"><span>Uptime</span><strong>{uptime}</strong></article>
        </div>
        <p>Operating system: {typeof data.operatingSystem === 'string' ? data.operatingSystem : 'Unavailable'}. Process sample: {typeof data.processSampleCount === 'number' ? data.processSampleCount : 0} visible processes.</p>
        <div className="chat-evidence-columns"><div><b>Highest CPU sample</b><ul>{cpu.map((process, index) => <li key={`${String(process.pid)}-${index}`}>{String(process.name ?? 'Unknown')} · {String(process.cpuPercent ?? '—')}%</li>)}</ul></div><div><b>Highest memory sample</b><ul>{memory.map((process, index) => <li key={`${String(process.pid)}-${index}`}>{String(process.name ?? 'Unknown')} · {String(process.memoryPercent ?? '—')}%</li>)}</ul></div></div>
        <small>Measurements only; the assistant does not apply unapproved alert thresholds. Process names are not proof of malware.</small>
      </>}
    </article>;
  };

  if (sessionId) return <section className="checks-page">
    <div className="feature-heading"><div><span className="feature-kicker">CHECK DETAILS</span><h1>{detail ? statusLabels[detail.session.status] : 'Computer check'}</h1><p>Review findings and the evidence collected by your assistant.</p></div><Link className="soft-action" to="/diagnostics">All checks</Link></div>
    {error && <div className="alert alert-error" role="alert">{error}</div>}
    <AsyncStateWrapper isLoading={loading} error={null} isEmpty={!detail} emptyMessage="This check is not available." onRetry={() => void loadDetail()}>
      {detail && <>
        {detail.session.status === 'waiting_for_agent' && <div className="alert alert-warning" role="status">Your computer is offline. The check will start when the assistant reconnects.</div>}
        <article className="card check-summary"><div><span className="feature-kicker">STARTED</span><time>{new Intl.DateTimeFormat('en', { dateStyle: 'medium', timeStyle: 'short' }).format(new Date(detail.session.createdAt))}</time></div><p>{detail.session.summary ?? 'No summary has been returned yet.'}</p></article>
        <div className="check-actions"><Link className="soft-action" to={`/chat?diagnosticSessionId=${detail.session.id}`}>Ask the technician about this check</Link>{detail.repairProposals.map((proposal) => typeof proposal.id === 'string' && <Link key={proposal.id} className="soft-action" to={`/repairs/${proposal.id}`}>{typeof proposal.title === 'string' ? proposal.title : 'Review repair suggestion'}</Link>)}</div>
        {(detail.checkResults ?? []).length > 0 && <div className="check-findings">{(detail.checkResults ?? []).map(renderCheckResult)}</div>}
        {detail.findings.length === 0 && (detail.checkResults ?? []).length === 0 ? <div className="chat-recent-empty">No findings have been recorded for this check.</div> : detail.findings.length > 0 && <div className="check-findings">{detail.findings.map((finding) => (
          <article className="card check-finding" key={finding.id}>
            <div className="check-finding-heading"><div><span className={`check-classification classification-${finding.classification}`}>{finding.classification.replaceAll('_', ' ')}</span><h2>{finding.title}</h2></div><span className="check-confidence">{finding.confidenceLevel} confidence</span></div>
            <p>{finding.explanation}</p>
            <h3>Evidence</h3><ul>{finding.evidence.map((item, index) => <li key={`${index}-${item}`}>{item}</li>)}</ul>
            <div className="chat-evidence-columns"><div><b>Checked</b>{finding.checkedItems.length ? <ul>{finding.checkedItems.map((item, index) => <li key={`${index}-${item}`}>{item}</li>)}</ul> : <p>No checks recorded.</p>}</div><div><b>Not checked</b>{finding.uncheckedItems.length ? <ul>{finding.uncheckedItems.map((item, index) => <li key={`${index}-${item}`}>{item}</li>)}</ul> : <p>Nothing pending.</p>}</div></div>
            {finding.knowledgeArticleId && <button className="soft-action" onClick={() => void openArticle(finding.knowledgeArticleId!)}>Open troubleshooting guide</button>}
          </article>
        ))}</div>}
      </>}
    </AsyncStateWrapper>
    {article && <div className="drawer-backdrop" onClick={() => setArticle(null)}><aside className="drawer-panel knowledge-drawer" role="dialog" aria-modal="true" aria-labelledby="article-title" onClick={(e) => e.stopPropagation()}><div className="page-heading"><h2 id="article-title">{article.title}</h2><button className="soft-action" onClick={() => setArticle(null)}>Close</button></div><p>{article.symptomsSummary}</p><h3>Diagnostic guidance</h3><p>{article.diagnosticGuidance}</p><h3>Safe suggestions</h3><p>{article.safeSolutionsSummary}</p></aside></div>}
  </section>;

  return <section className="checks-page">
    <div className="feature-heading"><div><span className="feature-kicker">YOUR COMPUTER</span><h1>Checks</h1><p>Run a check and review the evidence sent by your computer.</p></div><button className="soft-action" onClick={() => void loadList()}>Refresh</button></div>
    {error && <div className="alert alert-error" role="alert">{error}</div>}
    <form className="card check-request" onSubmit={(event) => void create(event)}><label htmlFor="symptom-description">What should the technician look into? <span>Optional</span></label><textarea id="symptom-description" className="form-input" maxLength={1000} rows={3} value={symptom} onChange={(event) => setSymptom(event.target.value)} placeholder="For example: the computer feels unusually slow"/><div className="check-request-footer"><span>{symptom.length}/1000</span><button className="btn btn-primary" type="submit" disabled={submitting}>{submitting ? 'Starting check…' : 'Start check'}</button></div></form>
    <label className="checks-filter">Status <select className="form-input" value={filter} onChange={(event) => setFilter(event.target.value)}><option value="">All checks</option>{Object.entries(statusLabels).map(([value, label]) => <option key={value} value={value}>{label}</option>)}</select></label>
    <AsyncStateWrapper isLoading={loading} error={error} isEmpty={sessions.length === 0} emptyMessage="No checks yet. Start a check when you need help." onRetry={() => void loadList()}>
      <div className="check-session-list">{sessions.map((session) => <Link className="check-session-card" key={session.id} to={`/diagnostics/${session.id}`}><div><span className={`check-classification status-${session.status}`}>{statusLabels[session.status]}</span><h2>{session.summary || 'Computer check'}</h2></div><time>{new Intl.DateTimeFormat('en', { dateStyle: 'medium', timeStyle: 'short' }).format(new Date(session.createdAt))}</time><span className="check-session-arrow" aria-hidden="true">→</span></Link>)}</div>
    </AsyncStateWrapper>
    {import.meta.env.VITE_USE_MOCKS === 'true' && <small className="mock-notice">Development data is marked MOCK_FIXTURE.</small>}
  </section>;
}
