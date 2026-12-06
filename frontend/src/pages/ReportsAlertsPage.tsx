import { useCallback, useEffect, useState } from 'react';
import { AsyncStateWrapper } from '../components/AsyncStateWrapper';
import { phase3Service } from '../services/phase3.service';
import type { Notification } from '../types/api';

export function NotificationsPage() {
  const [severity, setSeverity] = useState('');
  const [unreadOnly, setUnreadOnly] = useState(false);
  const [notifications, setNotifications] = useState<Notification[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    setLoading(true);
    try {
      setNotifications(await phase3Service.notifications(unreadOnly, severity));
      setError(null);
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Could not load notifications.');
    } finally {
      setLoading(false);
    }
  }, [unreadOnly, severity]);

  useEffect(() => { void load(); }, [load]);
  useEffect(() => {
    const interval = Number(import.meta.env.VITE_STATUS_POLL_INTERVAL_MS) || 60_000;
    const timer = window.setInterval(() => void load(), interval);
    return () => window.clearInterval(timer);
  }, [load]);

  const markRead = async (id: string) => {
    try { await phase3Service.markRead(id); await load(); }
    catch (e) { setError(e instanceof Error ? e.message : 'Could not update this notification.'); }
  };
  const markAllRead = async () => {
    try { await phase3Service.markAllRead(); await load(); }
    catch (e) { setError(e instanceof Error ? e.message : 'Could not update notifications.'); }
  };

  return (
    <section className="notifications-page">
      <div className="feature-heading">
        <div><span className="feature-kicker">STAY INFORMED</span><h1>Notifications</h1><p>Important changes and alerts from your computer.</p></div>
        <button type="button" className="soft-action" onClick={() => void load()}>Refresh</button>
      </div>
      <div className="notification-controls">
        <label>Severity
          <select className="form-input" value={severity} onChange={(e) => setSeverity(e.target.value)}>
            <option value="">All</option><option value="critical">Critical</option><option value="warning">Warning</option><option value="info">Info</option>
          </select>
        </label>
        <label className="notification-unread"><input type="checkbox" checked={unreadOnly} onChange={(e) => setUnreadOnly(e.target.checked)} /> Unread only</label>
        <button type="button" className="soft-action" onClick={() => void markAllRead()}>Mark all as read</button>
      </div>
      {error && <div className="alert alert-error" role="alert">{error}</div>}
      <AsyncStateWrapper isLoading={loading} error={null} isEmpty={notifications.length === 0} emptyMessage="You're all caught up.">
        <div className="notification-list">
          {notifications.map((item) => (
            <article className={`notification-card${item.isRead ? '' : ' notification-unread'}`} key={item.id}>
              <span className={`notification-dot severity-${item.severity}`} aria-hidden="true" />
              <div className="notification-main">
                <div className="notification-title-row"><h2>{item.title}</h2><span className={`severity-label severity-${item.severity}`}>{item.severity}</span></div>
                <p>{item.body}</p>
                <div className="notification-meta"><span>{item.reason}</span><span>{item.source}</span><time>{new Intl.DateTimeFormat('en', { dateStyle: 'medium', timeStyle: 'short' }).format(new Date(item.createdAt))}</time></div>
              </div>
              {!item.isRead && <button type="button" className="notification-mark-read" onClick={() => void markRead(item.id)}>Mark read</button>}
            </article>
          ))}
        </div>
      </AsyncStateWrapper>
    </section>
  );
}
