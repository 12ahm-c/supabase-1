import { useEffect, useState } from 'react';
import { useNavigate } from 'react-router-dom';

import { ApiRequestError } from '../services/apiClient';
import { devicesService } from '../services/devices.service';
import { privacyService } from '../services/privacy.service';
import { useAuth } from '../store/AuthContext';
import type { CollectionScopeResponse, LinkRequestResponse } from '../types/api';

const FALLBACK_SCOPE: CollectionScopeResponse = {
  collectedCategories: [
    { category: 'performance_metrics', purpose: 'CPU, memory, storage, battery, and temperature readings' },
    { category: 'system_events', purpose: 'Relevant Windows errors and system events' },
    { category: 'software_and_updates', purpose: 'Software, driver, and Windows update changes' },
  ],
  excludedData: ['Personal file contents', 'Passwords', 'Files uploaded without a separate, explicit request'],
  retentionPolicy: 'Data is retained according to the service retention policy.',
};

function isWindowsBrowser(): boolean {
  return typeof navigator !== 'undefined' && /Windows/i.test(navigator.userAgent);
}

function categoryTitle(category: string): string {
  const titles: Record<string, string> = {
    performance_metrics: 'Performance readings',
    system_events: 'Windows system events',
    software_and_updates: 'Software and updates',
  };
  return titles[category] ?? category.replaceAll('_', ' ');
}

export function DeviceLinkPage() {
  const { hasLinkedDevice, linkedDevice, refreshDeviceStatus } = useAuth();
  const navigate = useNavigate();
  const [scope, setScope] = useState<CollectionScopeResponse>(FALLBACK_SCOPE);
  const [consentChecked, setConsentChecked] = useState(false);
  const [linkRequest, setLinkRequest] = useState<LinkRequestResponse | null>(null);
  const [remainingSeconds, setRemainingSeconds] = useState(0);
  const [requestError, setRequestError] = useState<string | null>(null);
  const [isCreating, setIsCreating] = useState(false);
  const [installerDownloadStarted, setInstallerDownloadStarted] = useState(false);
  const [agentLaunchAttempted, setAgentLaunchAttempted] = useState(false);
  const [codeCopied, setCodeCopied] = useState(false);
  const [setupStep, setSetupStep] = useState<1 | 2>(1);
  const [confirmUnlink, setConfirmUnlink] = useState(false);
  const [unlinkConsent, setUnlinkConsent] = useState(false);
  const [isUnlinking, setIsUnlinking] = useState(false);
  const [unlinkError, setUnlinkError] = useState<string | null>(null);

  const onWindows = isWindowsBrowser();
  const agentInstallerUrl = ((import.meta.env.VITE_AGENT_INSTALLER_URL as string | undefined) || '/downloads/SmartPCTechnicianSetup-1.0.18.exe').trim();

  useEffect(() => {
    let active = true;
    privacyService.getCollectionScope()
      .then((result) => { if (active) setScope(result); })
      .catch(() => { if (active) setScope(FALLBACK_SCOPE); });
    return () => { active = false; };
  }, []);

  useEffect(() => {
    if (!linkRequest || hasLinkedDevice) return;
    const expiryMs = new Date(linkRequest.expiresAt).getTime();
    const updateCountdown = () => setRemainingSeconds(Math.max(0, Math.floor((expiryMs - Date.now()) / 1000)));
    updateCountdown();
    const timerId = window.setInterval(updateCountdown, 1000);
    const pollId = window.setInterval(async () => {
      try {
        if (await refreshDeviceStatus()) navigate('/chat', { replace: true });
      } catch {
        // Keep the pairing screen open during temporary connection failures.
      }
    }, 3000);
    return () => { window.clearInterval(timerId); window.clearInterval(pollId); };
  }, [linkRequest, hasLinkedDevice, refreshDeviceStatus, navigate]);

  async function handleGenerateCode() {
    setRequestError(null);
    setAgentLaunchAttempted(false);
    setCodeCopied(false);
    if (!consentChecked) {
      setRequestError('Please confirm the data collection consent before generating a pairing code.');
      return;
    }
    setIsCreating(true);
    try {
      setLinkRequest(await devicesService.createLinkRequest(true));
    } catch (error) {
      setRequestError(error instanceof ApiRequestError ? error.message : 'Could not create a pairing code. Please try again.');
    } finally {
      setIsCreating(false);
    }
  }

  function openAgentForLinking() {
    if (!linkRequest) return;
    const uri = new URL('smartpctechnician://link');
    uri.searchParams.set('code', linkRequest.linkingCode);
    setAgentLaunchAttempted(true);
    window.location.assign(uri.toString());
  }

  async function copyLinkingCode() {
    if (!linkRequest) return;
    try {
      await navigator.clipboard.writeText(linkRequest.linkingCode);
      setCodeCopied(true);
    } catch {
      setCodeCopied(false);
    }
  }

  async function handleUnlink() {
    setIsUnlinking(true);
    setUnlinkError(null);
    try {
      await devicesService.unlink();
      await refreshDeviceStatus();
      setConfirmUnlink(false);
      setUnlinkConsent(false);
      setLinkRequest(null);
      setSetupStep(1);
    } catch (error) {
      setUnlinkError(error instanceof ApiRequestError ? error.message : 'Could not unlink this computer. Please try again.');
    } finally {
      setIsUnlinking(false);
    }
  }

  const minutes = String(Math.floor(remainingSeconds / 60)).padStart(2, '0');
  const seconds = String(remainingSeconds % 60).padStart(2, '0');

  if (hasLinkedDevice && linkedDevice) {
    return (
      <main className="pair-page" dir="ltr">
        <section className="pair-card pair-linked">
          <div className="pair-status-icon" aria-hidden="true">✓</div>
          <p className="pair-eyebrow">COMPUTER SETUP COMPLETE</p>
          <h1>Your computer is connected</h1>
          <p className="pair-subtitle">{linkedDevice.deviceName} · {linkedDevice.osName} {linkedDevice.osVersion}</p>
          <button type="button" className="pair-button" onClick={() => navigate('/chat')}>Open chat</button>
          <button type="button" className="pair-text-button" onClick={() => { setUnlinkError(null); setConfirmUnlink(true); }}>Unlink this computer</button>
          {unlinkError && <div className="pair-error" role="alert">{unlinkError}</div>}
        </section>
        {confirmUnlink && (
          <div className="confirm-backdrop">
            <section className="confirm-dialog card" role="dialog" aria-modal="true" aria-labelledby="unlink-title">
              <h2 id="unlink-title">Unlink this computer?</h2>
              <p>This will stop syncing this computer with your account. Existing device history will be kept.</p>
              {unlinkError && <div className="alert alert-error" role="alert">{unlinkError}</div>}
              <label className="consent-label">
                <input type="checkbox" checked={unlinkConsent} onChange={(event) => setUnlinkConsent(event.target.checked)} />
                I confirm that I want to unlink this computer.
              </label>
              <div className="settings-actions">
                <button type="button" className="btn btn-danger" disabled={!unlinkConsent || isUnlinking} onClick={() => void handleUnlink()}>
                  {isUnlinking ? 'Unlinking…' : 'Confirm unlink'}
                </button>
                <button type="button" className="btn btn-secondary" disabled={isUnlinking} onClick={() => { setConfirmUnlink(false); setUnlinkConsent(false); }}>Cancel</button>
              </div>
            </section>
          </div>
        )}
      </main>
    );
  }

  return (
    <main className={`pair-page pair-page-step-${setupStep}`} dir="ltr">
      <section className="pair-card pair-card-wizard" aria-labelledby="pair-title">
        <header className="pair-topbar" aria-label="NOVA computer setup">
          <div className="pair-wordmark"><svg viewBox="0 0 32 32" aria-hidden="true"><path d="M16 1.5c2.3 7.8 5.2 10.7 14.5 14.5C21.2 18.3 18.3 21.2 16 30.5 13.7 21.2 10.8 18.3 1.5 16 10.8 13.7 13.7 10.8 16 1.5Z" fill="url(#pair-star)"/><defs><linearGradient id="pair-star"><stop stopColor="#73d9df"/><stop offset=".55" stopColor="#819dff"/><stop offset="1" stopColor="#d8f5ed"/></linearGradient></defs></svg><span>NOVA</span></div>
          <div className="pair-progress"><span>STEP {setupStep} OF 2</span><i aria-hidden="true"><b style={{ width: setupStep === 1 ? '48%' : '100%' }}/></i></div>
        </header>
        <div className="pair-main">
        <div className="pair-flow">
          <p className="pair-eyebrow">COMPUTER SETUP <span>·</span> STEP {setupStep} OF 2</p>
          <h1 id="pair-title">{setupStep === 1 ? 'Let’s connect your computer' : 'Finish connecting your computer'}</h1>
          <p className="pair-subtitle">
            {setupStep === 1
              ? 'To get started, open this page on the Windows 11 computer you want to monitor.'
              : 'Approve the data collection and pair the assistant with your account.'}
          </p>

          {setupStep === 1 ? (
            <>
              <ol className="pair-steps">
                <li><span>1.</span> Download the assistant</li>
                <li><span>2.</span> Install and run it</li>
                <li><span>3.</span> Approve the connection and get your pairing code</li>
              </ol>
              {onWindows ? (
                <a className="pair-button" href={agentInstallerUrl} download onClick={() => setInstallerDownloadStarted(true)}>
                  Download Smart PC Technician Assistant
                </a>
              ) : (
                <div className="pair-note" role="status">Open this page on your Windows 11 computer to download the assistant.</div>
              )}
              {installerDownloadStarted && <p className="pair-download-hint" role="status">Your browser saves the installer for security. Open Downloads (Ctrl+J in Chrome or Edge), then open the installer to finish setup.</p>}
              <button type="button" className="pair-text-button" onClick={() => setSetupStep(2)}>
                Already installed the assistant? Continue here
              </button>
            </>
          ) : (
            <>
              <div className="pair-privacy">
                <h2>What the assistant collects</h2>
                <ul>
                  {scope.collectedCategories.map((item) => <li key={item.category}>{categoryTitle(item.category)}</li>)}
                </ul>
                <p><strong>It never collects:</strong> personal file contents, passwords, or uploaded files without separate explicit consent.</p>
              </div>
              <label className="pair-consent">
                <input type="checkbox" checked={consentChecked} onChange={(event) => setConsentChecked(event.target.checked)} />
                <span>I agree to connect one Windows 11 computer and collect the diagnostic data listed above.</span>
              </label>
              {requestError && <div className="pair-error" role="alert">{requestError}</div>}
              {!linkRequest ? (
                <button type="button" className="pair-button" disabled={!consentChecked || isCreating} onClick={() => void handleGenerateCode()}>
                  {isCreating ? 'Creating pairing code…' : 'Create pairing code'}
                </button>
              ) : (
                <div className="pair-code-panel">
                  <p>Pairing code</p>
                  <div className="pair-code" data-testid="linking-code">{linkRequest.linkingCode}</div>
                  <button type="button" className="pair-text-button" onClick={() => void copyLinkingCode()}>
                    {codeCopied ? 'Code copied' : 'Copy pairing code'}
                  </button>
                  <button type="button" className="pair-button" disabled={agentLaunchAttempted} onClick={openAgentForLinking}>
                    {agentLaunchAttempted ? 'Starting assistant…' : 'Open assistant and connect'}
                  </button>
                  {agentLaunchAttempted && <p className="pair-download-hint" role="status">Starting the assistant. If no window appears after a short wait, open Smart PC Technician Agent from the Windows Start menu and enter this code.</p>}
                  {agentLaunchAttempted && <p className="pair-download-hint" role="status">If the assistant did not open, launch Smart PC Technician Agent from the Windows Start menu and enter the pairing code above.</p>}
                  <p className="pair-expiry">
                    {remainingSeconds > 0 ? `Code expires in ${minutes}:${seconds}. Waiting for the assistant…` : 'This code has expired. Create a new one to continue.'}
                  </p>
                  {remainingSeconds <= 0 && <button type="button" className="pair-text-button" onClick={() => setLinkRequest(null)}>Create a new code</button>}
                </div>
              )}
              <button type="button" className="pair-text-button" onClick={() => setSetupStep(1)}>Back to download instructions</button>
            </>
          )}
        </div>
        <div className="pair-illustration" aria-hidden="true">
          <img src="/nova-pairing-computer.webp" alt="" />
        </div>
        </div>

        <footer className="pair-footer">
          <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 2 20 5v6c0 5-3.4 8.6-8 11-4.6-2.4-8-6-8-11V5l8-3Z"/><path d="m8.5 12 2.2 2.2 4.8-5"/></svg>
          <span>No repairs will be made without your permission.</span>
        </footer>
      </section>
    </main>
  );
}
