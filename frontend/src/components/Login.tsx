import { useState, type FormEvent } from 'react';
import { ArrowRight, LockKeyhole, UserRound } from 'lucide-react';
import { useAuth } from '../contexts/AuthContext';
import ThemeToggle from './ThemeToggle';

interface LoginProps {
  onLogin: (login: string, password: string) => Promise<void>;
}

export default function Login({ onLogin }: LoginProps) {
  const [loginName, setLoginName] = useState('');
  const [password, setPassword] = useState('');
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);
  const { refresh } = useAuth();

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setError('');
    setBusy(true);
    try {
      await onLogin(loginName.trim(), password);
      await refresh();
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : 'Login failed');
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="login-screen">
      <div className="absolute top-5 right-5">
        <ThemeToggle />
      </div>
      <form className="login-card" onSubmit={handleSubmit}>
        <img
          src="/sapient-ai-logo.png"
          alt="Sapient-AI"
          className="h-12 w-12 rounded-[14px] object-contain"
        />
        <div className="text-center">
          <h1 className="font-display text-[30px] leading-[1.1] text-text-main tracking-[-0.3px]">
            Sapient-AI
          </h1>
          <p className="text-[13px] text-text-2 mt-2">
            Your school communication, quietly orchestrated.
          </p>
        </div>

        <label className="login-field">
          <span className="login-field-label">Login</span>
          <span className="login-field-input">
            <UserRound className="w-4 h-4 text-text-3 shrink-0" strokeWidth={1.6} />
            <input
              value={loginName}
              onChange={(event) => setLoginName(event.target.value)}
              autoComplete="username"
              placeholder="Your login"
              required
            />
          </span>
        </label>

        <label className="login-field">
          <span className="login-field-label">Password</span>
          <span className="login-field-input">
            <LockKeyhole className="w-4 h-4 text-text-3 shrink-0" strokeWidth={1.6} />
            <input
              type="password"
              value={password}
              onChange={(event) => setPassword(event.target.value)}
              autoComplete="current-password"
              placeholder="Your password"
              required
            />
          </span>
        </label>

        {error && <p className="login-error">{error}</p>}

        <button className="login-submit" type="submit" disabled={busy}>
          {busy ? 'Signing in…' : 'Sign in'}
          <ArrowRight className="w-4 h-4" strokeWidth={1.8} />
        </button>
        <p className="text-[11px] text-text-3 text-center">
          Access is managed by your school administrator.
        </p>
      </form>
    </div>
  );
}
