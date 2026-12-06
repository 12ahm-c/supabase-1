import { useEffect, useRef, useState, type ReactNode } from 'react';
import { Link, NavLink, useLocation, useNavigate } from 'react-router-dom';

import { useAuth } from '../store/AuthContext';
import { SettingsDialog } from '../pages/SettingsPage';

type IconName =
  | 'home'
  | 'computer'
  | 'bell'
  | 'settings'
  | 'chat'
  | 'checks'
  | 'software'
  | 'history'
  | 'repairs'
  | 'logout';

function accountInitials(value?: string | null) {
  const words = (value ?? 'A').trim().split(/\s+/).filter(Boolean);
  return words.length > 1
    ? `${words[0][0]}${words[1][0]}`.toUpperCase()
    : words[0].slice(0, 2).toUpperCase();
}

function Icon({ name }: { name: IconName }) {
  const shared = {
    fill: 'none',
    stroke: 'currentColor',
    strokeWidth: 1.8,
    strokeLinecap: 'round' as const,
    strokeLinejoin: 'round' as const,
  };
  const shapes: Record<IconName, ReactNode> = {
    home: (
      <>
        <path d="m3 10.5 9-7.5 9 7.5V20a1 1 0 0 1-1 1h-5.5v-6.5h-5V21H4a1 1 0 0 1-1-1z" />
      </>
    ),
    computer: (
      <>
        <rect x="3" y="4" width="18" height="13" rx="2" />
        <path d="M8 21h8m-4-4v4" />
      </>
    ),
    bell: (
      <>
        <path d="M18 9a6 6 0 0 0-12 0c0 7-3 7-3 9h18c0-2-3-2-3-9" />
        <path d="M10 21h4" />
      </>
    ),
    settings: (
      <>
        <circle cx="12" cy="12" r="3" />
        <path d="M19.4 15a1.65 1.65 0 0 0 .33 1.82l.06.06a2 2 0 1 1-2.83 2.83l-.06-.06a1.65 1.65 0 0 0-1.82-.33 1.65 1.65 0 0 0-1 1.51V21a2 2 0 1 1-4 0v-.09A1.65 1.65 0 0 0 9 19.4a1.65 1.65 0 0 0-1.82.33l-.06.06a2 2 0 1 1-2.83-2.83l.06-.06a1.65 1.65 0 0 0 .33-1.82 1.65 1.65 0 0 0-1.51-1H3a2 2 0 1 1 0-4h.09A1.65 1.65 0 0 0 4.6 9a1.65 1.65 0 0 0-.33-1.82l-.06-.06a2 2 0 1 1 2.83-2.83l.06.06a1.65 1.65 0 0 0 1.82.33H9a1.65 1.65 0 0 0 1-1.51V3a2 2 0 1 1 4 0v.09a1.65 1.65 0 0 0 1 1.51 1.65 1.65 0 0 0 1.82-.33l.06-.06a2 2 0 1 1 2.83 2.83l-.06.06a1.65 1.65 0 0 0-.33 1.82V9c.26.6.77 1.02 1.41 1.11H21a2 2 0 1 1 0 4h-.09a1.65 1.65 0 0 0-1.51 1Z" />
      </>
    ),
    chat: (
      <>
        <path d="M20 11.5a7.5 7.5 0 0 1-7.5 7.5H6l-3 2v-5.2A7.5 7.5 0 1 1 20 11.5Z" />
        <path d="M8.5 11.5h.01M12 11.5h.01M15.5 11.5h.01" strokeWidth="2.5" />
      </>
    ),
    checks: (
      <>
        <rect x="4" y="3" width="16" height="18" rx="2" />
        <path d="M8 8h8M8 13l2.5 2.5L16 10" />
      </>
    ),
    software: (
      <>
        <rect x="3" y="3" width="7" height="7" rx="1.5" />
        <rect x="14" y="3" width="7" height="7" rx="1.5" />
        <rect x="3" y="14" width="7" height="7" rx="1.5" />
        <rect x="14" y="14" width="7" height="7" rx="1.5" />
      </>
    ),
    history: (
      <>
        <circle cx="12" cy="12" r="9" />
        <path d="M12 7v5l3.5 2" />
      </>
    ),
    repairs: (
      <>
        <path d="M14.7 6.3a4 4 0 0 0-5.4 5.4L4 17l3 3 5.3-5.3a4 4 0 0 0 5.4-5.4l-2.3 2.3-2-2 2.3-2.3Z" />
      </>
    ),
    logout: (
      <>
        <path d="M10 17l5-5-5-5m5 5H3" />
        <path d="M12 3h7a2 2 0 0 1 2 2v14a2 2 0 0 1-2 2h-7" />
      </>
    ),
  };
  return (
    <svg viewBox="0 0 24 24" aria-hidden="true" {...shared}>
      {shapes[name]}
    </svg>
  );
}

const DESKTOP_NAV: { to: string; label: string; icon: IconName }[] = [
  { to: '/chat', label: 'Assistant', icon: 'chat' },
  { to: '/metrics', label: 'My PC', icon: 'computer' },
  { to: '/diagnostics', label: 'Checks', icon: 'checks' },
  { to: '/history/software-updates', label: 'Software', icon: 'software' },
  { to: '/history/faults-repairs', label: 'History', icon: 'history' },
  { to: '/repairs', label: 'Repairs', icon: 'repairs' },
];

const MOBILE_NAV: { to: string; label: string; icon: IconName }[] = [
  { to: '/chat', label: 'Assistant', icon: 'chat' },
  { to: '/metrics', label: 'My PC', icon: 'computer' },
  { to: '/diagnostics', label: 'Checks', icon: 'checks' },
  { to: '/history/software-updates', label: 'Software', icon: 'software' },
  { to: '/history/faults-repairs', label: 'History', icon: 'history' },
];

export function AppShellLayout({ children }: { children: ReactNode }) {
  const { user, linkedDevice, hasLinkedDevice, logout } = useAuth();
  const location = useLocation();
  const navigate = useNavigate();
  const [accountOpen, setAccountOpen] = useState(false);
  const [settingsOpen, setSettingsOpen] = useState(false);
  const accountMenuRef = useRef<HTMLDivElement>(null);

  const isChat = location.pathname.startsWith('/chat');
  const connection = linkedDevice?.connectionState ?? 'offline';
  const statusLabel =
    connection === 'online' ? 'Connected' : connection === 'stale' ? 'Sync delayed' : 'Offline';
  const syncAge = linkedDevice?.lastSyncAt
    ? (() => {
        const minutes = Math.max(0, Math.floor((Date.now() - new Date(linkedDevice.lastSyncAt).getTime()) / 60_000));
        return minutes < 1 ? 'Synced just now' : `Synced ${minutes}m ago`;
      })()
    : 'Not synced';

  useEffect(() => {
    setAccountOpen(false);
  }, [location.pathname]);

  useEffect(() => {
    if (!accountOpen) return;
    const handleClickOutside = (event: MouseEvent) => {
      if (accountMenuRef.current && !accountMenuRef.current.contains(event.target as Node)) {
        setAccountOpen(false);
      }
    };
    window.addEventListener('mousedown', handleClickOutside);
    return () => window.removeEventListener('mousedown', handleClickOutside);
  }, [accountOpen]);

  return (
    <div className={`app-shell app-shell-nova${isChat ? ' app-shell-chat' : ''}`} dir="ltr">
      <header className="app-topbar">
        <div className="topbar-left-group">
          <Link className="nova-shell-brand" to="/chat" aria-label="NOVA home">
            <svg viewBox="0 0 32 32" aria-hidden="true">
              <defs>
                <linearGradient id="nova-shell-star" x1="0" y1="0" x2="1" y2="1">
                  <stop stopColor="#73d9df" />
                  <stop offset=".55" stopColor="#819dff" />
                  <stop offset="1" stopColor="#d8f5ed" />
                </linearGradient>
              </defs>
              <path
                d="M16 1.5c2.3 7.8 5.2 10.7 14.5 14.5C21.2 18.3 18.3 21.2 16 30.5 13.7 21.2 10.8 18.3 1.5 16 10.8 13.7 13.7 10.8 16 1.5Z"
                fill="url(#nova-shell-star)"
              />
            </svg>
            <span>NOVA</span>
          </Link>
        </div>

        <nav className="topbar-nav" aria-label="Main navigation">
          {DESKTOP_NAV.map((item) => (
            <NavLink
              key={item.to}
              to={item.to}
              className={({ isActive }) => `topbar-nav-link${isActive ? ' active' : ''}`}
            >
              <Icon name={item.icon} />
              <span>{item.label}</span>
            </NavLink>
          ))}
        </nav>

        <div className="topbar-right-group">
          <Link
            to={hasLinkedDevice ? '/metrics' : '/link-device'}
            className={`device-chip ${hasLinkedDevice ? `device-${connection}` : 'device-offline'}`}
            title={hasLinkedDevice ? `${linkedDevice?.deviceName ?? 'My PC'} · ${syncAge}` : 'Connect your Windows PC'}
          >
            <Icon name="computer" />
            <span className="device-chip-name">{linkedDevice?.deviceName ?? 'My PC'}</span>
            <span className="device-chip-separator" aria-hidden="true">·</span>
            <span className="device-chip-status">{hasLinkedDevice ? statusLabel : 'Not connected'}</span>
            <i aria-hidden="true" />
          </Link>

          <Link
            to="/notifications"
            className={`icon-action${location.pathname.startsWith('/notifications') ? ' active' : ''}`}
            aria-label="Notifications"
            title="Notifications"
          >
            <Icon name="bell" />
          </Link>

          <button
            type="button"
            className={`icon-action${settingsOpen ? ' active' : ''}`}
            onClick={() => setSettingsOpen(true)}
            aria-label="Settings"
            title="Settings"
            aria-expanded={settingsOpen}
          >
            <Icon name="settings" />
          </button>

          <div className="account-menu-wrap" ref={accountMenuRef}>
            <button
              type="button"
              className={`icon-action account-action${accountOpen ? ' active' : ''}`}
              aria-label="Account menu"
              aria-expanded={accountOpen}
              onClick={() => setAccountOpen((open) => !open)}
              title={user?.email ?? 'Account'}
            >
              <span className="account-initials">{accountInitials(user?.fullName || user?.email)}</span>
            </button>
            {accountOpen && (
              <div className="account-popover" role="menu">
                <div className="account-popover-user">
                  <strong>{user?.fullName || 'Your account'}</strong>
                  <span>{user?.email}</span>
                </div>
                <div className="account-popover-links">
                  <Link to="/link-device" onClick={() => setAccountOpen(false)}>
                    <Icon name="computer" />
                    <span>{hasLinkedDevice ? 'Manage computer' : 'Connect computer'}</span>
                  </Link>
                  <Link to="/settings/history-diagnostics" onClick={() => setAccountOpen(false)}>
                    <Icon name="history" />
                    <span>History &amp; diagnostics</span>
                  </Link>
                  <button
                    type="button"
                    onClick={() => {
                      setAccountOpen(false);
                      setSettingsOpen(true);
                    }}
                  >
                    <Icon name="settings" />
                    <span>Settings</span>
                  </button>
                </div>
                <button type="button" className="account-popover-signout" onClick={() => void logout()}>
                  <Icon name="logout" />
                  <span>Sign out</span>
                </button>
              </div>
            )}
          </div>
        </div>
      </header>

      <main className="app-main">{children}</main>

      {settingsOpen && (
        <SettingsDialog
          onClose={() => setSettingsOpen(false)}
          onHome={() => {
            setSettingsOpen(false);
            navigate('/chat');
          }}
        />
      )}

      <nav className="mobile-bottom-nav" aria-label="Mobile navigation">
        {MOBILE_NAV.map((item) => (
          <NavLink
            key={item.to}
            to={item.to}
            className={({ isActive }) => `mobile-nav-link${isActive ? ' active' : ''}`}
          >
            <Icon name={item.icon} />
            <span>{item.label}</span>
          </NavLink>
        ))}
      </nav>
    </div>
  );
}
