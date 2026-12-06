import { useCallback, useEffect, useState } from 'react';
import { AsyncStateWrapper } from '../components/AsyncStateWrapper';
import { MetricCard } from '../components/MetricCard';
import { phase3Service } from '../services/phase3.service';
import type { MetricSample, MetricsHistoryResponse } from '../types/api';

export function MetricsPage() {
  const [latest, setLatest] = useState<MetricSample | null>(null);
  const [history, setHistory] = useState<MetricsHistoryResponse | null>(null);
  const [page, setPage] = useState(1);
  const [from, setFrom] = useState('');
  const [to, setTo] = useState('');
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const load = useCallback(async () => {
    setLoading(true);
    try {
      const [current, past] = await Promise.all([
        phase3Service.latestMetric(),
        phase3Service.metricHistory(page, from || undefined, to || undefined),
      ]);
      setLatest(current);
      setHistory(past);
      setError(null);
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Could not load computer metrics.');
    } finally {
      setLoading(false);
    }
  }, [page, from, to]);
  useEffect(() => { void load(); }, [load]);

  const samples = [...(history?.samples ?? [])].reverse();
  const localInput = (value: string) => value
    ? new Date(value).toLocaleString('sv-SE').replace(' ', 'T').slice(0, 16)
    : '';

  return <section className="metrics-page">
    <div className="feature-heading">
      <div><span className="feature-kicker">YOUR COMPUTER</span><h1>My PC</h1><p>Computer health readings and recent trends.</p></div>
      <button type="button" className="soft-action" onClick={() => void load()}>Refresh</button>
    </div>
    <AsyncStateWrapper isLoading={loading} error={error} isEmpty={!latest} emptyMessage="No computer readings have been recorded yet." onRetry={() => void load()}>
      {latest && <>
        {(latest.connectionState !== 'online' || latest.isStale) && <div className="alert alert-warning">Computer status: {latest.connectionState === 'offline' ? 'Offline' : 'Data may be out of date'}. These readings are not live.</div>}
        <div className="metric-grid">
          <MetricCard title="CPU usage" value={latest.cpuPercent} unit="%" digits={1} />
          <MetricCard title="Memory usage" value={latest.ramPercent} unit="%" digits={1} />
          <MetricCard title="Memory used" value={latest.ramUsedMb} unit="MB" />
          <MetricCard title="Storage used" value={latest.storageUsedPercent} unit="%" digits={1} />
          <MetricCard title="Storage available" value={latest.storageFreeGb} unit="GB" digits={2} />
          <MetricCard title="Battery" value={latest.batteryPercent} unit="%" status={latest.batteryStatus} digits={1} />
          <MetricCard title="Temperature" value={latest.temperatureC} unit="°C" status={latest.temperatureStatus} digits={1} />
          <article className="metric-card" aria-label="Last measured">
            <div className="metric-card-heading"><span>Last measured</span></div>
            <strong style={{ fontSize: '1.15rem', lineHeight: 1.35 }}>
              {new Intl.DateTimeFormat('en', { dateStyle: 'medium', timeStyle: 'short' }).format(new Date(latest.occurredAt))}
            </strong>
            <span className="metric-card-status">{latest.isStale ? 'Sync may be delayed' : 'Latest saved snapshot'}</span>
          </article>
        </div>
        <div className="card"><h2>Date range</h2><div className="filter-row">
          <label>From <input className="form-input" type="datetime-local" value={localInput(from)} onChange={(e) => { setPage(1); setFrom(e.target.value ? new Date(e.target.value).toISOString() : ''); }} /></label>
          <label>To <input className="form-input" type="datetime-local" value={localInput(to)} onChange={(e) => { setPage(1); setTo(e.target.value ? new Date(e.target.value).toISOString() : ''); }} /></label>
        </div></div>
        <div className="card"><h2>Metric trends</h2>{history?.trendSummary.transientSpikesFiltered && <p>Short-lived spikes are filtered according to server rules.</p>}
          <div className="trend-list">{samples.map((sample) => <div className="trend-row" key={sample.id}>
            <time>{new Intl.DateTimeFormat('en', { dateStyle: 'short', timeStyle: 'short' }).format(new Date(sample.occurredAt))}</time>
            <span>CPU {sample.cpuPercent}%</span><span>Memory {sample.ramPercent}%</span><span>Storage {sample.storageUsedPercent}%</span>
            <div className="trend-track"><i style={{ width: `${sample.cpuPercent}%` }} /></div>
          </div>)}</div>
          <div className="pagination-row"><button className="btn btn-secondary" disabled={page <= 1} onClick={() => setPage((value) => value - 1)}>Previous</button><span>Page {page}</span><button className="btn btn-secondary" disabled={samples.length < 50} onClick={() => setPage((value) => value + 1)}>Next</button></div>
        </div>
      </>}
    </AsyncStateWrapper>
  </section>;
}
