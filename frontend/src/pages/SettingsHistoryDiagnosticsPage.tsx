import { Link } from 'react-router-dom';

export function SettingsHistoryDiagnosticsPage() {
  return (
    <section className="nova-settings-history">
      <div className="feature-heading">
        <div>
          <span className="feature-kicker">NOVA PREFERENCES</span>
          <h1>History &amp; diagnostics</h1>
          <p>Review activity from your computer and start a check when you need one.</p>
        </div>
        <Link className="soft-action" to="/settings">
          Back to settings
        </Link>
      </div>
      <article className="nova-history-card">
        <div className="nova-history-section">
          <div>
            <h2>Computer history</h2>
            <p>Review recorded checks, issues, repairs, and sync activity.</p>
          </div>
          <Link className="nova-primary-link" to="/history/faults-repairs">
            Open history
          </Link>
        </div>
        <div className="nova-history-section">
          <div>
            <h2>Diagnostic checks</h2>
            <p>Start a system check or review the results of previous checks.</p>
          </div>
          <Link className="nova-primary-link" to="/diagnostics">
            View checks
          </Link>
        </div>
        <div className="nova-history-section">
          <div>
            <h2>Software activity</h2>
            <p>See software and update information recorded from your computer.</p>
          </div>
          <Link className="nova-primary-link" to="/history/software-updates">
            View software history
          </Link>
        </div>
        <p className="nova-settings-footnote">Only information received from your connected computer appears here.</p>
      </article>
    </section>
  );
}
