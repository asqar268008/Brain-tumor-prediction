import React, { useEffect, useRef, useState } from 'react';
import { createRoot } from 'react-dom/client';
import { createPortal } from 'react-dom';

const authRoot = createRoot(document.getElementById('auth-root'));
const appShell = document.getElementById('app-shell');
const accountRoot = document.getElementById('account-root');

function readResetToken() {
  const hash = window.location.hash.startsWith('#') ? window.location.hash.slice(1) : '';
  const hashToken = new URLSearchParams(hash).get('reset_token');
  if (hashToken) return hashToken;
  // Backward compatibility with legacy ?reset_token=... links.
  return new URLSearchParams(window.location.search).get('reset_token') || '';
}

async function postAuth(path, payload) {
  const response = await fetch(`/auth/${path}`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
    credentials: 'same-origin'
  });
  const result = await response.json().catch(() => ({}));
  if (!response.ok) {
    throw new Error(result.detail || 'We could not complete your request. Please try again.');
  }
  return result;
}

function BrandMark() {
  return (
    <div className="auth-brand">
      <div className="auth-brand-icon" aria-hidden="true">
        <svg viewBox="0 0 32 32" fill="none">
          <path d="M16 4a11 11 0 0 0-5.8 20.35c.75.47 1.8-.06 1.8-.94V20a4 4 0 0 1 4-4h1a4 4 0 0 0 4-4V9a5 5 0 0 0-5-5Z" stroke="currentColor" strokeWidth="2" />
          <path d="M10 12h.01M15 8h.01M21 19h.01M16 25v3m-5-4v3" stroke="currentColor" strokeWidth="2.5" strokeLinecap="round" />
        </svg>
      </div>
      <span>NeuroScan <strong>AI</strong></span>
    </div>
  );
}

function EyeIcon({ visible }) {
  return (
    <svg viewBox="0 0 24 24" fill="none" aria-hidden="true">
      {visible ? (
        <>
          <path d="M3 3l18 18M10.6 10.6a2 2 0 0 0 2.8 2.8" />
          <path d="M9.9 5.2A10.8 10.8 0 0 1 12 5c5 0 8.3 4.5 9 6-.3.7-1.3 2.2-2.8 3.6M6.2 6.2C4.3 7.5 3.3 9.2 3 11c.7 1.5 4 6 9 6 1 0 2-.2 2.8-.5" />
        </>
      ) : (
        <>
          <path d="M2.8 12s3.2-6 9.2-6 9.2 6 9.2 6-3.2 6-9.2 6-9.2-6-9.2-6Z" />
          <circle cx="12" cy="12" r="2.5" />
        </>
      )}
    </svg>
  );
}

function Field({ label, type = 'text', value, onChange, autoComplete, placeholder, required = true, minLength, maxLength }) {
  const [visible, setVisible] = useState(false);
  const isPassword = type === 'password';

  return (
    <label className="auth-field">
      <span className="auth-field-label">{label}</span>
      <span className={`auth-input-wrap ${isPassword ? 'has-password-toggle' : ''}`}>
        <input
          type={isPassword && visible ? 'text' : type}
          value={value}
          onChange={onChange}
          autoComplete={autoComplete}
          placeholder={placeholder}
          required={required}
          minLength={minLength}
          maxLength={maxLength}
        />
        {isPassword && (
          <button
            type="button"
            className="password-toggle"
            onClick={() => setVisible((current) => !current)}
            aria-label={visible ? 'Hide password' : 'Show password'}
          >
            <EyeIcon visible={visible} />
          </button>
        )}
      </span>
    </label>
  );
}

function AuthPage({ initialMode, initialError = '', initialEmail = '', onAuthenticated, onResetComplete }) {
  const [mode, setMode] = useState(initialMode);
  const [name, setName] = useState('');
  const [email, setEmail] = useState(initialEmail);
  const [password, setPassword] = useState('');
  const [passwordConfirm, setPasswordConfirm] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(initialError);
  const [notice, setNotice] = useState('');
  const [resetToken] = useState(readResetToken);

  useEffect(() => {
    setError(initialError);
  }, [initialError]);

  function changeMode(nextMode) {
    setMode(nextMode);
    setPassword('');
    setPasswordConfirm('');
    setError('');
    setNotice('');
  }

  async function submit(event) {
    event.preventDefault();
    if ((mode === 'signup' || mode === 'reset') && password !== passwordConfirm) {
      setError('The passwords do not match.');
      return;
    }
    setBusy(true);
    setError('');
    setNotice('');

    try {
      if (mode === 'signup') {
        const result = await postAuth('signup', { name, email, password });
        onAuthenticated(result.user);
      } else if (mode === 'signin') {
        const result = await postAuth('login', { email, password });
        onAuthenticated(result.user);
      } else if (mode === 'forgot') {
        const result = await postAuth('forgot-password', { email });
        setNotice(result.message);
      } else {
        const result = await postAuth('reset-password', { token: resetToken, password });
        window.history.replaceState({}, '', window.location.pathname);
        setPassword('');
        setPasswordConfirm('');
        setNotice(result.message);
        setMode('signin');
        onResetComplete();
      }
    } catch (requestError) {
      setError(requestError.message);
    } finally {
      setBusy(false);
    }
  }

  const isSignup = mode === 'signup';
  const isForgot = mode === 'forgot';
  const isReset = mode === 'reset';
  const title = isSignup ? 'Create your account' : isForgot ? 'Reset your password' : isReset ? 'Choose a new password' : 'Welcome back';
  const description = isSignup
    ? 'Create a secure account to access your MRI analysis workspace.'
    : isForgot
      ? 'Enter your account email and we’ll send a secure reset link.'
      : isReset
        ? 'Set a new password to secure your NeuroScan account.'
        : 'Sign in to continue to your secure MRI analysis workspace.';

  return (
    <main className="auth-page">
      <section className="auth-story">
        <BrandMark />
        <div className="auth-story-copy">
          <span className="auth-eyebrow"><span /> PRIVATE WORKSPACE ACCESS</span>
          <h1>Clarity for every scan.<br /><em>Confidence in every step.</em></h1>
          <p>A focused workspace for AI-assisted brain MRI image analysis and report generation.</p>
        </div>
        <div className="auth-visual" aria-hidden="true">
          <div className="visual-orbit orbit-one" />
          <div className="visual-orbit orbit-two" />
          <div className="visual-core">
            <svg viewBox="0 0 120 120" fill="none">
              <path d="M60 17c-19 0-34 15-34 34 0 12 6 21 15 27v18c0 4 3 7 7 7h24c4 0 7-3 7-7V78c9-6 15-15 15-27 0-19-15-34-34-34Z" stroke="currentColor" strokeWidth="2" />
              <path d="M60 22v73M43 40c8 2 12 8 12 15s-4 12-10 15m32-30c-8 2-12 8-12 15s4 12 10 15M48 91h24m-23 8h22" stroke="currentColor" strokeWidth="2" strokeLinecap="round" />
              <circle cx="45" cy="50" r="3" fill="currentColor" />
              <circle cx="75" cy="50" r="3" fill="currentColor" />
              <circle cx="60" cy="69" r="3" fill="currentColor" />
            </svg>
          </div>
          <div className="visual-chip chip-top">MRI IMAGE ANALYSIS</div>
          <div className="visual-chip chip-bottom"><span /> SECURE SESSION</div>
        </div>
        <div className="auth-story-foot">
          <span>DESIGNED FOR RESPONSIBLE REVIEW</span>
          <span>AI SUPPORT · CLINICIAN REVIEW REQUIRED</span>
        </div>
      </section>

      <section className="auth-form-side">
        <div className="auth-mobile-brand"><BrandMark /></div>
        <div className="auth-form-card">
          <div className="auth-form-heading">
            <span className="auth-step">{isSignup ? 'GET STARTED' : isForgot || isReset ? 'ACCOUNT RECOVERY' : 'SECURE SIGN IN'}</span>
            <h2>{title}</h2>
            <p>{description}</p>
          </div>

          <form onSubmit={submit}>
            {isSignup && (
              <Field label="Full name" value={name} onChange={(event) => setName(event.target.value)} autoComplete="name" placeholder="Your name" maxLength={100} />
            )}
            {!isReset && (
              <Field label="Email address" type="email" value={email} onChange={(event) => setEmail(event.target.value)} autoComplete="email" placeholder="you@organization.com" maxLength={254} />
            )}
            {!isForgot && (
              <Field
                label={isReset ? 'New password' : 'Password'}
                type="password"
                value={password}
                onChange={(event) => setPassword(event.target.value)}
                autoComplete={isReset ? 'new-password' : isSignup ? 'new-password' : 'current-password'}
                placeholder={isReset || isSignup ? 'At least 12 characters' : 'Enter your password'}
                minLength={isSignup || isReset ? 12 : 1}
                maxLength={128}
              />
            )}
            {(isSignup || isReset) && (
              <Field
                label="Confirm password"
                type="password"
                value={passwordConfirm}
                onChange={(event) => setPasswordConfirm(event.target.value)}
                autoComplete="new-password"
                placeholder="Re-enter your password"
                minLength={12}
                maxLength={128}
              />
            )}
            {isSignup && <p className="password-hint">Use at least 12 characters. A unique passphrase is recommended.</p>}

            {error && <div className="auth-message auth-error" role="alert">{error}</div>}
            {notice && <div className="auth-message auth-success" role="status">{notice}</div>}

            <button type="submit" className="auth-submit" disabled={busy || (isReset && !resetToken)}>
              {busy ? <span className="auth-spinner" /> : null}
              {busy ? 'Please wait…' : isSignup ? 'Create account' : isForgot ? 'Send reset link' : isReset ? 'Update password' : 'Sign in'}
              {!busy && <span aria-hidden="true">→</span>}
            </button>
          </form>

          {!isSignup && !isForgot && !isReset && (
            <button type="button" className="auth-text-link forgot-link" onClick={() => changeMode('forgot')}>Forgot password?</button>
          )}
          {isForgot && (
            <button type="button" className="auth-text-link back-link" onClick={() => changeMode('signin')}>← Back to sign in</button>
          )}
          {isReset && !resetToken && <p className="auth-message auth-error">This reset link is missing or invalid. Request a new one.</p>}

          <div className="auth-divider"><span>SECURE ACCESS</span></div>
          <p className="auth-switch">
            {isSignup ? 'Already have an account?' : 'New to NeuroScan AI?'}
            <button type="button" className="auth-text-link" onClick={() => changeMode(isSignup ? 'signin' : 'signup')}>
              {isSignup ? 'Sign in' : 'Create account'}
            </button>
          </p>
        </div>
        <div className="auth-legal">
          <span>Protected account access</span>
          <span>•</span>
          <span>Not a substitute for professional medical advice</span>
        </div>
      </section>
    </main>
  );
}

function SessionControls({ user, onSignOut }) {
  return (
    <div className="session-controls">
      <span className="session-avatar" aria-hidden="true">{user.name.trim().charAt(0).toUpperCase()}</span>
      <span className="session-user">{user.name}</span>
      <button type="button" onClick={onSignOut}>Sign out</button>
    </div>
  );
}

function AuthApp() {
  const [user, setUser] = useState(null);
  const [checking, setChecking] = useState(true);
  const [connectionError, setConnectionError] = useState('');
  const [authNoticeError, setAuthNoticeError] = useState('');
  const [resetToken, setResetToken] = useState(readResetToken);
  const skipNextMeCheck = useRef(false);

  useEffect(() => {
    if (resetToken) {
      setChecking(false);
      return;
    }
    if (skipNextMeCheck.current) {
      skipNextMeCheck.current = false;
      setChecking(false);
      return;
    }
    fetch('/auth/me', { credentials: 'same-origin' })
      .then(async (response) => {
        if (response.status === 401) return null;
        if (!response.ok) throw new Error('Unable to verify your session.');
        return (await response.json()).user;
      })
      .then((currentUser) => setUser(currentUser))
      .catch(() => setConnectionError('Unable to connect to NeuroScan AI. Check that the application server is running and try again.'))
      .finally(() => setChecking(false));
  }, [resetToken]);

  useEffect(() => {
    function handleUnauthorized(event) {
      setUser(null);
      setAuthNoticeError(event.detail?.message || 'Your session has expired. Sign in again.');
      window.dispatchEvent(new CustomEvent('neuroscan:signed-out'));
    }
    window.addEventListener('neuroscan:unauthorized', handleUnauthorized);
    return () => window.removeEventListener('neuroscan:unauthorized', handleUnauthorized);
  }, []);

  useEffect(() => {
    appShell.hidden = !user || Boolean(resetToken);
  }, [user, resetToken]);

  async function signOut() {
    try {
      const response = await fetch('/auth/logout', {
        method: 'POST',
        credentials: 'same-origin'
      });
      if (!response.ok) throw new Error('Sign out failed. Please try again.');
      setUser(null);
      setAuthNoticeError('');
      window.dispatchEvent(new CustomEvent('neuroscan:signed-out'));
    } catch (error) {
      setConnectionError(error.message);
    }
  }

  function handleResetComplete() {
    skipNextMeCheck.current = true;
    setUser(null);
    setAuthNoticeError('');
    setResetToken('');
    window.dispatchEvent(new CustomEvent('neuroscan:signed-out'));
  }

  if (checking) {
    return <div className="auth-loading" role="status"><span className="auth-spinner" /> Securing your workspace…</div>;
  }

  if (connectionError && !user) {
    return (
      <div className="auth-loading auth-load-error" role="alert">
        <p>{connectionError}</p>
        <button type="button" onClick={() => window.location.reload()}>Retry</button>
      </div>
    );
  }

  if (user && !resetToken) {
    return createPortal(<SessionControls user={user} onSignOut={signOut} />, accountRoot);
  }

  return (
    <AuthPage
      initialMode={resetToken ? 'reset' : 'signin'}
      initialError={authNoticeError}
      onAuthenticated={(authenticatedUser) => {
        setAuthNoticeError('');
        setUser(authenticatedUser);
      }}
      onResetComplete={handleResetComplete}
    />
  );
}

authRoot.render(<AuthApp />);
