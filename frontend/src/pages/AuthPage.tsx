import { useState, type FormEvent } from 'react';
import { Navigate, useNavigate, useSearchParams } from 'react-router-dom';

import { AuthLayout } from '../layouts/AuthLayout';
import { ApiRequestError } from '../services/apiClient';
import { useAuth } from '../store/AuthContext';

type AuthMode = 'login' | 'register';

export function AuthPage() {
  const { user, hasLinkedDevice, login, register } = useAuth();
  const navigate = useNavigate();
  const [searchParams, setSearchParams] = useSearchParams();
  const [mode, setMode] = useState<AuthMode>(() => searchParams.get('mode') === 'register' ? 'register' : 'login');
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [fullName, setFullName] = useState('');
  const [showPassword, setShowPassword] = useState(false);
  const [fieldErrors, setFieldErrors] = useState<Record<string, string>>({});
  const [formError, setFormError] = useState<string | null>(null);
  const [isSubmitting, setIsSubmitting] = useState(false);

  if (user) return <Navigate to={hasLinkedDevice ? '/chat' : '/link-device'} replace />;

  function validateClient(): boolean {
    const errors: Record<string, string> = {};
    if (!email.trim() || !/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(email.trim())) {
      errors.email = 'Enter a valid email address.';
    }
    if (mode === 'register' && password.length < 8) {
      errors.password = 'Password must be at least 8 characters.';
    } else if (mode === 'login' && !password) {
      errors.password = 'Enter your password.';
    }
    if (mode === 'register' && !fullName.trim()) {
      errors.fullName = 'Enter your full name.';
    } else if (mode === 'register' && fullName.trim().length > 100) {
      errors.fullName = 'Name must be 100 characters or fewer.';
    }
    setFieldErrors(errors);
    return Object.keys(errors).length === 0;
  }

  async function handleSubmit(event: FormEvent) {
    event.preventDefault();
    setFormError(null);
    if (!validateClient()) return;
    setIsSubmitting(true);
    try {
      const linked = mode === 'login'
        ? await login(email.trim(), password)
        : await register(email.trim(), password, fullName.trim() || undefined);
      navigate(linked ? '/chat' : '/link-device', { replace: true });
    } catch (err) {
      if (err instanceof ApiRequestError) {
        setFormError(err.message);
        if (err.fields) setFieldErrors(err.fields);
      } else {
        setFormError('Could not connect to the server. Please try again later.');
      }
    } finally {
      setIsSubmitting(false);
    }
  }

  function changeMode(nextMode: AuthMode) {
    setMode(nextMode);
    setSearchParams({ mode: nextMode }, { replace: true });
    setFieldErrors({});
    setFormError(null);
  }

  return (
    <AuthLayout variant={mode}>
      <section className="auth-content" aria-labelledby="auth-heading">
        <h1 id="auth-heading">{mode === 'login' ? 'Sign in to NOVA' : 'Create your account'}</h1>
        <p className="auth-intro">{mode === 'login' ? 'Continue to your personal computer assistant.' : 'Start with your email. Your assistant will guide you through connecting your Windows PC.'}</p>

        {formError && <div className="alert alert-error" role="alert">{formError}</div>}
        <form className="auth-form" onSubmit={(event) => void handleSubmit(event)} noValidate>
          {mode === 'register' && (
            <div className="auth-field">
              <label htmlFor="fullName">Full name</label>
              <input id="fullName" name="fullName" type="text" autoComplete="name" maxLength={100} required
                value={fullName} onChange={(event) => setFullName(event.target.value)} placeholder="Enter your full name" />
              {fieldErrors.fullName && <div className="field-error">{fieldErrors.fullName}</div>}
            </div>
          )}
          <div className="auth-field">
            <label htmlFor="email">Email address</label>
            <input id="email" name="email" type="email" autoComplete="email" value={email}
              onChange={(event) => setEmail(event.target.value)} placeholder="Your email address" dir="ltr" />
            {fieldErrors.email && <div className="field-error">{fieldErrors.email}</div>}
          </div>
          <div className="auth-field">
            <label htmlFor="password">Password</label>
            <div className="auth-password-wrap">
              <input id="password" name="password" type={showPassword ? 'text' : 'password'}
                autoComplete={mode === 'login' ? 'current-password' : 'new-password'} value={password}
                onChange={(event) => setPassword(event.target.value)} placeholder={mode === 'register' ? 'Create a password' : 'Enter your password'} dir="ltr" />
              <button className="auth-password-toggle" type="button" onClick={() => setShowPassword((shown) => !shown)}
                aria-label={showPassword ? 'Hide password' : 'Show password'} title={showPassword ? 'Hide password' : 'Show password'}>
                {showPassword ? (
                  <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M3 3l18 18M10.6 10.6a2 2 0 0 0 2.8 2.8" /><path d="M9.9 5.2A10.8 10.8 0 0 1 12 5c5.5 0 9 7 9 7a13 13 0 0 1-3.1 3.7M6.2 6.3C3.9 7.8 3 12 3 12s3.5 7 9 7c1 0 1.9-.2 2.7-.6" /></svg>
                ) : (
                  <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M3 12s3.5-7 9-7 9 7 9 7-3.5 7-9 7-9-7-9-7Z" /><circle cx="12" cy="12" r="3" /></svg>
                )}
              </button>
            </div>
            {mode === 'register' && <p className="auth-password-hint">At least 8 characters</p>}
            {fieldErrors.password && <div className="field-error">{fieldErrors.password}</div>}
          </div>

          <button type="submit" className="auth-submit" disabled={isSubmitting}>
            {isSubmitting ? 'Please wait…' : mode === 'login' ? 'Sign in' : 'Create Account'}
          </button>
        </form>

        <p className="auth-switch">
          {mode === 'login' ? 'New to NOVA?' : 'Already have an account?'}{' '}
          <button type="button" onClick={() => changeMode(mode === 'login' ? 'register' : 'login')}>
            {mode === 'login' ? 'Create account' : 'Sign in'}
          </button>
        </p>
      </section>
    </AuthLayout>
  );
}
