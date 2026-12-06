import { useEffect, useState, type ReactNode } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { AsyncStateWrapper } from '../components/AsyncStateWrapper';
import { phase3Service } from '../services/phase3.service';
import { useAuth } from '../store/AuthContext';
import type { CollectionScopeResponse } from '../types/api';
import { NotificationsPage } from './ReportsAlertsPage';

type Action = 'revoke' | 'unlink' | 'delete';
type SettingsSection = 'account' | 'computer' | 'privacy' | 'notifications' | 'history' | 'about';

const labels: Record<Action, string> = {
  revoke: 'Revoke assistant access',
  unlink: 'Unlink computer',
  delete: 'Delete computer data',
};

const collectionLabels: Record<string, string> = {
  performance_metrics: 'Performance readings: CPU, memory, storage, battery, and temperature',
  system_events: 'Relevant Windows errors and system events',
  software_and_updates: 'Installed software, drivers, and Windows updates',
};

function SettingsIcon({ kind }: { kind: SettingsSection | 'home' | 'chevron' }) {
  const shared = {
    viewBox: '0 0 24 24',
    fill: 'none',
    stroke: 'currentColor',
    strokeWidth: 1.8,
    strokeLinecap: 'round' as const,
    strokeLinejoin: 'round' as const,
    'aria-hidden': true as const,
  };
  const paths: Record<SettingsSection | 'home' | 'chevron', ReactNode> = {
    account: (
      <>
        <circle cx="12" cy="8" r="3.5" />
        <path d="M5 20a7 7 0 0 1 14 0" />
      </>
    ),
    computer: (
      <>
        <rect x="3" y="4" width="18" height="13" rx="2" />
        <path d="M8 21h8m-4-4v4" />
      </>
    ),
    privacy: (
      <>
        <path d="M12 2 20 5v6c0 5-3.4 8.6-8 11-4.6-2.4-8-6-8-11V5l8-3Z" />
        <path d="m8.5 12 2.2 2.2 4.8-5" />
      </>
    ),
    notifications: (
      <>
        <path d="M18 9a6 6 0 0 0-12 0c0 7-3 7-3 9h18c0-2-3-2-3-9" />
        <path d="M10 21h4" />
      </>
    ),
    history: (
      <>
        <circle cx="12" cy="12" r="9" />
        <path d="M12 7v5l3.5 2" />
      </>
    ),
    about: (
      <>
        <circle cx="12" cy="12" r="9" />
        <path d="M12 16v-4m0-4h.01" />
      </>
    ),
    home: <path d="m3 10.5 9-7.5 9 7.5V20a1 1 0 0 1-1 1h-5.5v-6.5h-5V21H4a1 1 0 0 1-1-1z" />,
    chevron: <path d="m6 9 6 6 6-6" />,
  };
  return <svg {...shared}>{paths[kind]}</svg>;
}

function SettingsAccordion({
  section,
  title,
  description,
  open,
  onToggle,
  children,
}: {
  section: SettingsSection;
  title: string;
  description: string;
  open: boolean;
  onToggle: (section: SettingsSection) => void;
  children: ReactNode;
}) {
  return (
    <section className={`settings-accordion${open ? ' is-open' : ''}`}>
      <button
        type="button"
        className="settings-accordion-trigger"
        aria-expanded={open}
        aria-controls={`settings-panel-${section}`}
        onClick={() => onToggle(section)}
      >
        <span className="settings-accordion-icon">
          <SettingsIcon kind={section} />
        </span>
        <span>
          <b>{title}</b>
          <small>{description}</small>
        </span>
        <span className="settings-accordion-chevron" aria-hidden="true">
          <SettingsIcon kind="chevron" />
        </span>
      </button>
      {open && (
        <div id={`settings-panel-${section}`} className="settings-accordion-body">
          {children}
        </div>
      )}
    </section>
  );
}

export function SettingsDialog({ onClose, onHome }: { onClose?: () => void; onHome?: () => void }) {
  const { user, linkedDevice, hasLinkedDevice, refreshDeviceStatus } = useAuth();
  const navigate = useNavigate();
  const [scope, setScope] = useState<CollectionScopeResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [message, setMessage] = useState('');
  const [action, setAction] = useState<Action | null>(null);
  const [confirmed, setConfirmed] = useState(false);
  const [busy, setBusy] = useState(false);
  const [openSection, setOpenSection] = useState<SettingsSection | null>('account');

  useEffect(() => {
    phase3Service
      .collectionScope()
      .then(setScope)
      .catch((e) => setError(e instanceof Error ? e.message : 'Could not load privacy settings.'))
      .finally(() => setLoading(false));
  }, []);

  useEffect(() => {
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key === 'Escape' && !action) onClose?.();
    };
    window.addEventListener('keydown', onKeyDown);
    return () => window.removeEventListener('keydown', onKeyDown);
  }, [action, onClose]);

  const toggleSection = (section: SettingsSection) => {
    setOpenSection((current) => (current === section ? null : section));
  };

  const execute = async () => {
    if (!action || !confirmed) return;
    setBusy(true);
    setError(null);
    setMessage('');
    try {
      if (action === 'revoke') await phase3Service.revokeCredentials();
      if (action === 'unlink') {
        await phase3Service.unlink();
        await refreshDeviceStatus();
      }
      if (action === 'delete') await phase3Service.deleteDeviceData();
      setMessage(`${labels[action]} completed.`);
      setAction(null);
      setConfirmed(false);
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Could not complete this action.');
    } finally {
      setBusy(false);
    }
  };

  const close = () => {
    if (!busy && !action) onClose?.();
  };

  return (
    <div
      className="settings-modal-backdrop"
      onMouseDown={(event) => {
        if (event.target === event.currentTarget) close();
      }}
    >
      <section className="settings-modal" role="dialog" aria-modal="true" aria-labelledby="settings-dialog-title">
        <header className="settings-modal-header">
          <div>
            <span className="feature-kicker">NOVA PREFERENCES</span>
            <h1 id="settings-dialog-title">Settings</h1>
            <p>Manage your account and computer.</p>
          </div>
          <div className="settings-header-actions">
            <button
              type="button"
              className="settings-home-button"
              disabled={busy || action !== null}
              onClick={() => {
                close();
                (onHome ?? (() => navigate('/chat')))();
              }}
            >
              <SettingsIcon kind="home" />
              <span>Home</span>
            </button>
            <button
              type="button"
              className="settings-modal-close"
              onClick={close}
              aria-label="Close settings"
              disabled={busy || action !== null}
            >
              &times;
            </button>
          </div>
        </header>

        <div className="settings-modal-content">
          {!hasLinkedDevice && (
            <div className="alert alert-warning">
              No computer is connected to this account.{' '}
              <button
                type="button"
                className="settings-inline-link"
                onClick={() => {
                  close();
                  navigate('/link-device');
                }}
              >
                Connect a computer
              </button>
              .
            </div>
          )}
          {message && (
            <div className="alert alert-success" role="status">
              {message}
            </div>
          )}
          {error && (
            <div className="alert alert-error" role="alert">
              {error}
            </div>
          )}

          <SettingsAccordion
            section="account"
            title="Account"
            description="Profile and sign-in"
            open={openSection === 'account'}
            onToggle={toggleSection}
          >
            <div className="nova-settings-account">
              <span className="nova-settings-avatar">
                {(user?.fullName || user?.email || 'A').slice(0, 1).toUpperCase()}
              </span>
              <div>
                <small>ACCOUNT</small>
                <h2>{user?.fullName || 'Your account'}</h2>
                <p>{user?.email}</p>
              </div>
            </div>
          </SettingsAccordion>

          <SettingsAccordion
            section="computer"
            title="Connected computer"
            description="Device status and assistant"
            open={openSection === 'computer'}
            onToggle={toggleSection}
          >
            {linkedDevice ? (
              <div className="settings-device-card">
                <div>
                  <span className="feature-kicker">CONNECTED COMPUTER</span>
                  <h2>{linkedDevice.deviceName}</h2>
                  <p>
                    {linkedDevice.osName} {linkedDevice.osVersion} &middot; {linkedDevice.architecture}
                  </p>
                </div>
                <div className="settings-device-meta">
                  <span>Assistant version {linkedDevice.agentVersion}</span>
                  <span>
                    Last seen {linkedDevice.lastSeenAt ? new Date(linkedDevice.lastSeenAt).toLocaleString('en') : 'Unavailable'}
                  </span>
                </div>
                <div className="settings-actions">
                  <button
                    type="button"
                    className="soft-action"
                    disabled={!hasLinkedDevice}
                    onClick={() => setAction('revoke')}
                  >
                    Revoke assistant access
                  </button>
                  <button
                    type="button"
                    className="soft-action"
                    disabled={!hasLinkedDevice}
                    onClick={() => setAction('unlink')}
                  >
                    Unlink computer
                  </button>
                  <button
                    type="button"
                    className="soft-action settings-danger"
                    disabled={!hasLinkedDevice}
                    onClick={() => setAction('delete')}
                  >
                    Delete computer data
                  </button>
                </div>
              </div>
            ) : (
              <p className="settings-accordion-copy">
                Connect a Windows computer to view its status and manage the NOVA assistant.
              </p>
            )}
          </SettingsAccordion>

          <SettingsAccordion
            section="privacy"
            title="Privacy & access"
            description="Authorized access and collected data"
            open={openSection === 'privacy'}
            onToggle={toggleSection}
          >
            <AsyncStateWrapper
              isLoading={loading}
              error={null}
              isEmpty={!scope}
              emptyMessage="Privacy details are unavailable."
            >
              {scope && (
                <div className="settings-privacy-copy">
                  <p>
                    The assistant collects only the technical information needed to monitor and troubleshoot this
                    computer.
                  </p>
                  <h3>Collected</h3>
                  <ul>
                    {scope.collectedCategories.map((item) => (
                      <li key={item.category}>
                        {collectionLabels[item.category] ?? item.category.replaceAll('_', ' ')}
                      </li>
                    ))}
                  </ul>
                  <h3>Never collected</h3>
                  <ul>
                    <li>Personal file contents</li>
                    <li>Passwords</li>
                    <li>Files uploaded without separate explicit consent</li>
                  </ul>
                </div>
              )}
            </AsyncStateWrapper>
          </SettingsAccordion>

          <SettingsAccordion
            section="notifications"
            title="Notifications"
            description="Alerts and updates"
            open={openSection === 'notifications'}
            onToggle={toggleSection}
          >
            <div className="settings-notifications-embedded">
              <NotificationsPage />
            </div>
          </SettingsAccordion>

          <SettingsAccordion
            section="history"
            title="History & diagnostics"
            description="Checks, issues, repairs and sync activity"
            open={openSection === 'history'}
            onToggle={toggleSection}
          >
            <div className="settings-history-summary">
              <h3>Computer history</h3>
              <p>
                Review recorded checks, issues, repairs, software changes, and sync activity from the History and
                Checks areas of NOVA.
              </p>
              <h3>Diagnostic preferences</h3>
              <p>System checks are read-only. NOVA asks before making changes to your computer.</p>
              <div className="settings-actions">
                <Link
                  to="/settings/history-diagnostics"
                  className="soft-action"
                  onClick={() => close()}
                >
                  Open history &amp; diagnostics
                </Link>
              </div>
            </div>
          </SettingsAccordion>

          <SettingsAccordion
            section="about"
            title="About NOVA"
            description="Version and support"
            open={openSection === 'about'}
            onToggle={toggleSection}
          >
            <p className="settings-accordion-copy">
              NOVA helps you understand your computer, review its health, and find items in your projects. You stay in
              control of every action.
            </p>
          </SettingsAccordion>
        </div>

        <footer className="settings-modal-footer">NOVA asks before making changes to your computer.</footer>
      </section>

      {action && (
        <div className="confirm-backdrop">
          <section className="confirm-dialog card" role="dialog" aria-modal="true" aria-labelledby="confirm-title">
            <h2 id="confirm-title">Confirm: {labels[action]}</h2>
            <p>
              {action === 'delete'
                ? 'This permanently deletes saved measurements, system events, software history, and diagnostic records for this computer.'
                : action === 'unlink'
                  ? 'This disconnects the computer from your account and stops future syncing. Existing history remains saved.'
                  : 'The assistant will no longer be able to sync data to your account.'}
            </p>
            <label className="consent-label">
              <input type="checkbox" checked={confirmed} onChange={(e) => setConfirmed(e.target.checked)} /> I confirm
              that I want to continue.
            </label>
            <div className="settings-actions">
              <button
                type="button"
                className="btn btn-danger"
                disabled={!confirmed || busy}
                onClick={() => void execute()}
              >
                {busy ? 'Working…' : 'Confirm'}
              </button>
              <button
                type="button"
                className="btn btn-secondary"
                disabled={busy}
                onClick={() => {
                  setAction(null);
                  setConfirmed(false);
                }}
              >
                Cancel
              </button>
            </div>
          </section>
        </div>
      )}
    </div>
  );
}

export function SettingsPage() {
  const navigate = useNavigate();
  return <SettingsDialog onClose={() => navigate('/chat')} />;
}
