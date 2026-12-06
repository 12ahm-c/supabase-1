import type { ConnectionState } from '../types/api';

interface ConnectionStatusBannerProps {
  connectionState: ConnectionState;
  lastSeenAt: string | null;
  lastSyncAt: string | null;
}

const labels: Record<ConnectionState, string> = {
  online: 'Online',
  offline: 'Offline',
  stale: 'Sync delayed',
};

function formatTime(value: string | null): string {
  if (!value) return 'Unavailable';
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? 'Unavailable' : new Intl.DateTimeFormat('en', { dateStyle: 'medium', timeStyle: 'short' }).format(date);
}

export function ConnectionStatusBanner({ connectionState, lastSeenAt, lastSyncAt }: ConnectionStatusBannerProps) {
  return <section className={`connection-banner connection-${connectionState}`} role="status">
    <strong><span className={`status-dot ${connectionState}`} />{labels[connectionState]}</strong>
    <span>Last connection: {formatTime(lastSeenAt)}</span>
    <span>Last sync: {formatTime(lastSyncAt)}</span>
  </section>;
}
