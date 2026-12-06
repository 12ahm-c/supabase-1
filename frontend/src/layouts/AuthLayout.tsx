import type { ReactNode } from 'react';
import { Link } from 'react-router-dom';

export function AuthLayout({ children, variant = 'login' }: { children: ReactNode; variant?: 'login' | 'register' }) {
  return (
    <div className={`auth-screen auth-screen-${variant}`} dir="ltr">
      <header className="auth-topbar">
        <Link className="auth-wordmark" to="/" aria-label="NOVA home">
          <svg viewBox="0 0 32 32" aria-hidden="true"><path d="M16 1.5c2.3 7.8 5.2 10.7 14.5 14.5C21.2 18.3 18.3 21.2 16 30.5 13.7 21.2 10.8 18.3 1.5 16 10.8 13.7 13.7 10.8 16 1.5Z" fill="url(#nova-auth-star)"/><defs><linearGradient id="nova-auth-star"><stop stopColor="#73d9df"/><stop offset=".55" stopColor="#819dff"/><stop offset="1" stopColor="#d8f5ed"/></linearGradient></defs></svg>
          <span>NOVA</span>
        </Link>
        <Link className="auth-home-link" to="/">Back to home</Link>
      </header>
      <main className={`auth-panel auth-panel-${variant}`}>
        <aside className="auth-story" aria-label="About NOVA">
          <img className="auth-story-art" src={variant === 'login' ? '/nova-login-art.png' : '/nova-signup-art.png'} alt="" />
          {variant === 'login' ? <div className="auth-story-copy-block">
            <p className="auth-story-kicker">WELCOME BACK</p>
            <h2>Your computer<br/>is ready<br/>when you are.</h2>
            <p className="auth-story-copy">Pick up where you left off, with your device and<br className="auth-wide-break"/> projects in sync.</p>
          </div> : <div className="auth-story-copy-block">
            <p className="auth-story-kicker">A BETTER WAY TO CARE FOR YOUR PC</p>
            <h2>A little more<br/>clarity. A lot more<br/>control.</h2>
            <p className="auth-story-copy">Your assistant helps you understand your<br className="auth-wide-break"/> computer and projects &mdash; and always asks<br className="auth-wide-break"/> before taking action.</p>
          </div>}
        </aside>
        <section className="auth-form-side">
          {children}
          <footer className="auth-privacy">
            <svg viewBox="0 0 24 24" aria-hidden="true"><rect x="5" y="10" width="14" height="11" rx="2"/><path d="M8 10V7a4 4 0 0 1 8 0v3M12 14v3"/></svg>
            <span>{variant === 'login' ? <>Secure access. Your computer<br/>stays under your control.</> : 'Your files remain private. You stay in control.'}</span>
          </footer>
        </section>
      </main>
    </div>
  );
}
