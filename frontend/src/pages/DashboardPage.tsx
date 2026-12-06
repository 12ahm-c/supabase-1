import { useCallback, useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { AsyncStateWrapper } from '../components/AsyncStateWrapper';
import { ConnectionStatusBanner } from '../components/ConnectionStatusBanner';
import { useAuth } from '../store/AuthContext';
import { phase3Service } from '../services/phase3.service';
import type { DashboardResponse } from '../types/api';

const healthLabels = { healthy: 'Healthy', warning: 'Needs attention', critical: 'Critical', unknown: 'Unknown' } as const;
const formatTime = (value: string | null) => value ? new Intl.DateTimeFormat('en', { dateStyle: 'medium', timeStyle: 'short' }).format(new Date(value)) : 'Unavailable';

function MetricTile({ title, value, unit }: { title: string; value: number | null; unit: string }) {
  const shown = value === null ? 'Unavailable' : `${value.toFixed(0)}${unit}`;
  return <article className="dash-metric card"><div className="dash-metric-top"><span>{title}</span></div><div className="dash-metric-value">{shown}</div><div className="dash-meter" aria-label={`${title}: ${shown}`}><i style={{ width: `${Math.max(0, Math.min(value ?? 0, 100))}%` }} /></div><small>{value === null ? 'No reading available' : 'Latest reading'}</small></article>;
}

export function DashboardPage() {
  const { user, linkedDevice } = useAuth();
  const [data, setData] = useState<DashboardResponse | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const load = useCallback(async () => {
    setLoading(true);
    try { setData(await phase3Service.dashboard()); setError(null); }
    catch (e) { setError(e instanceof Error ? e.message : 'Could not load the dashboard.'); }
    finally { setLoading(false); }
  }, []);
  useEffect(() => { void load(); }, [load]);

  const metrics = data?.latestMetrics;
  const alerts = (data?.recentAlerts ?? []).slice(0, 3) as { title?: string; createdAt?: string }[];
  return <section className="dashboard-page">
    <div className="page-heading dash-welcome"><div><span className="dash-eyebrow">YOUR WORKSPACE</span><h1>Welcome, {user?.fullName || user?.email?.split('@')[0] || 'there'}</h1><p>Here is your computer&apos;s latest status.</p></div><button className="btn btn-secondary" onClick={() => void load()}>Refresh</button></div>
    <AsyncStateWrapper isLoading={loading} error={error} onRetry={() => void load()}>
      {data && !data.hasLinkedDevice ? <div className="alert alert-warning" role="status">No computer is connected. <Link to="/link-device" className="btn btn-primary">Connect a computer</Link></div> : data?.deviceStatus && <>
        <section className="dash-device-card card"><div className="dash-device-ident"><span className="dash-device-icon" aria-hidden="true">PC</span><div><h2>{linkedDevice?.deviceName ?? data.deviceStatus.deviceName}</h2><p>Connected computer</p></div></div><div className="dash-device-status"><strong>{data.deviceStatus.connectionState}</strong><small>Last sync {formatTime(data.deviceStatus.lastSyncAt)}</small></div></section>
        <ConnectionStatusBanner connectionState={data.deviceStatus.connectionState} lastSeenAt={data.deviceStatus.lastSeenAt} lastSyncAt={data.deviceStatus.lastSyncAt} />
        <div className="dash-overview"><section className="dash-health card"><span className="dash-eyebrow">COMPUTER HEALTH</span><div className={`health-orbit health-${data.deviceStatus.overallHealth}`}><div><strong>{healthLabels[data.deviceStatus.overallHealth]}</strong><span>Based on the latest saved status</span></div></div><Link to="/diagnostics" className="btn btn-secondary">Start a check</Link></section>
          <div className="dash-metrics-grid"><MetricTile title="CPU" value={metrics?.cpuPercent ?? null} unit="%"/><MetricTile title="Memory" value={metrics?.ramPercent ?? null} unit="%"/><MetricTile title="Storage used" value={metrics?.storageUsedPercent ?? null} unit="%"/></div>
        </div>
        <section className="card dash-alerts-card"><div className="dash-section-heading"><div><h2>Recent alerts</h2><p>Notices saved for this computer</p></div><span className="dash-count">{data.unreadAlertsCount}</span></div><div className="dash-stat-row"><span>Active issues</span><strong>{data.activeIssuesCount}</strong></div><div className="dash-stat-row"><span>Approvals waiting for you</span><strong>{data.pendingApprovalsCount}</strong></div>{alerts.length ? <ul className="dash-alert-list">{alerts.map((alert, index) => <li key={`${alert.createdAt ?? 'alert'}-${index}`}><span className="status-dot warning"/><span>{alert.title ?? 'Alert'}<small>{alert.createdAt ? formatTime(alert.createdAt) : ''}</small></span></li>)}</ul> : <p className="dash-empty">No recent alerts.</p>}<Link to="/notifications" className="btn btn-secondary">View notifications</Link></section>
        <div className="dash-footer-note">Last reading: {formatTime(metrics?.occurredAt ?? null)}{metrics?.temperatureC != null && <span> &middot; Temperature {metrics.temperatureC.toFixed(1)}&#176;C</span>}{metrics?.batteryPercent != null && <span> &middot; Battery {metrics.batteryPercent.toFixed(0)}%</span>}</div>
      </>}
    </AsyncStateWrapper>
  </section>;
}
