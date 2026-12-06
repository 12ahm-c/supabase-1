import { Link } from 'react-router-dom';
import '../styles/welcome.css';

function NovaMark() {
  return <svg viewBox="0 0 48 48" aria-hidden="true" className="nova-mark">
    <defs><linearGradient id="nova-star" x1="0" y1="0" x2="1" y2="1"><stop stopColor="#e8f6ff"/><stop offset=".45" stopColor="#82a9ff"/><stop offset="1" stopColor="#75f0d6"/></linearGradient></defs>
    <path d="M24 1.5c3.6 12.2 8.3 16.9 22.5 22.5C32.3 27.6 27.6 32.3 24 46.5 20.4 32.3 15.7 27.6 1.5 24 15.7 18.4 20.4 13.7 24 1.5Z" fill="url(#nova-star)"/>
    <circle cx="24" cy="24" r="4.2" fill="#fff"/>
  </svg>;
}

function FeatureIcon({ kind }: { kind: 'computer' | 'search' | 'shield' }) {
  const icon = {
    computer: <><rect x="3" y="4" width="18" height="13" rx="1.8"/><path d="M8 21h8m-4-4v4"/></>,
    search: <><circle cx="10.8" cy="10.8" r="6.8"/><path d="m16 16 5 5"/></>,
    shield: <><path d="M12 2 20 5v6c0 5-3.4 8.6-8 11-4.6-2.4-8-6-8-11V5l8-3Z"/><path d="m8.5 12 2.2 2.2 4.8-5"/></>,
  }[kind];
  return <svg viewBox="0 0 24 24" aria-hidden="true" fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" strokeLinejoin="round">{icon}</svg>;
}

export function WelcomePage() {
  return <div className="welcome-page" dir="ltr">
    <header className="welcome-nav">
      <Link className="welcome-brand" to="/" aria-label="Nova home"><NovaMark/><span>NOVA</span></Link>
      <nav aria-label="Main navigation">
        <a href="#how-it-works">How it works</a>
        <a href="#privacy">Privacy</a>
        <Link className="welcome-signin" to="/auth?mode=login">Sign in</Link>
      </nav>
    </header>

    <main>
      <section className="welcome-hero" aria-labelledby="welcome-title">
        <div className="welcome-copy">
          <p className="welcome-eyebrow">YOUR COMPUTER, UNDERSTOOD</p>
          <h1 id="welcome-title">Meet the assistant that lives in your computer.</h1>
          <p className="welcome-description">Understand your system. Explore your projects.<br className="welcome-desktop-break"/> Get things done — <span>with your approval.</span></p>
          <div className="welcome-actions">
            <Link className="welcome-primary" to="/auth?mode=register">Get started <span aria-hidden="true">→</span></Link>
            <a className="welcome-secondary" href="#how-it-works">See how it works <span aria-hidden="true">→</span></a>
          </div>
          <div className="welcome-features" aria-label="What Nova can help with">
            <div><FeatureIcon kind="computer"/><span>Understand<br/>your computer</span></div>
            <div><FeatureIcon kind="search"/><span>Find anything<br/>in your projects</span></div>
            <div><FeatureIcon kind="shield"/><span>Take action<br/>with your approval</span></div>
          </div>
        </div>

        <div className="welcome-visual" aria-label="Illustration of a connected computer assistant">
          <div className="welcome-starfield" aria-hidden="true"/>
          <div className="welcome-orbit welcome-orbit-a" aria-hidden="true"/>
          <div className="welcome-orbit welcome-orbit-b" aria-hidden="true"/>
          <div className="welcome-orbit welcome-orbit-c" aria-hidden="true"/>
          <div className="welcome-orbit welcome-orbit-d" aria-hidden="true"/>
          <div className="welcome-core" aria-hidden="true"><span/></div>
          <div className="welcome-system-card">
            <div className="welcome-system-head">
              <span className="welcome-monitor-icon"><FeatureIcon kind="computer"/></span>
              <span><b>Your PC</b><small>Preview · ready when you are</small></span>
            </div>
            <div className="welcome-system-line"><i/><span>Understand your system</span></div>
            <div className="welcome-system-line"><i/><span>Explore your projects</span></div>
            <div className="welcome-system-foot"><FeatureIcon kind="shield"/> Your approval comes first</div>
          </div>
        </div>
      </section>

      <section id="how-it-works" className="welcome-how" aria-labelledby="how-title">
        <p className="welcome-eyebrow">A CLEARER WAY TO GET HELP</p>
        <h2 id="how-title">Your computer. One conversation.</h2>
        <div className="welcome-steps">
          <article><span>01</span><h3>Ask naturally</h3><p>Describe a problem or tell Nova what you are trying to do.</p></article>
          <article><span>02</span><h3>See what it finds</h3><p>Nova uses your connected computer to gather relevant information.</p></article>
          <article><span>03</span><h3>Choose what happens</h3><p>Review each proposed change and approve it before it runs.</p></article>
        </div>
      </section>
    </main>

    <footer id="privacy" className="welcome-privacy"><FeatureIcon kind="shield"/><span>Your files stay yours. Nothing changes without your permission.</span></footer>
  </div>;
}
