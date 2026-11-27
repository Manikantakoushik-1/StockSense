import { useEffect, useState } from 'react';
import type { FormEvent } from 'react';
import { BarChart3, LockKeyhole } from 'lucide-react';
import { login, logout, onSessionExpired } from './auth';
import type { Account } from './auth';
import App from './App';
import './session.css';

export default function SessionGate() {
  const [account, setAccount] = useState<Account | null>(null);
  const [username, setUsername] = useState('');
  const [password, setPassword] = useState('');
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);
  useEffect(() => onSessionExpired(() => { setAccount(null); setPassword(''); setError('Session ended. Sign in to continue.'); }), []);
  async function submit(event: FormEvent) {
    event.preventDefault(); setBusy(true); setError('');
    try { const next = await login(username, password); setPassword(''); setAccount(next); }
    catch (e) { setError(e instanceof Error ? e.message : 'Sign-in failed.'); }
    finally { setBusy(false); }
  }
  async function signOut() {
    try { await logout(); setError(''); }
    catch (e) { setError(e instanceof Error ? e.message : 'Server sign-out failed.'); }
  }
  if (account) return <App account={account} onLogout={() => void signOut()} />;
  return <main className="session-screen"><section className="session-card">
    <div className="session-brand"><BarChart3 size={26}/><strong>stocksense.</strong></div>
    <span className="session-kicker">STOCKSENSE 1.0 · SECURE WORKSPACE</span><h1>Sign in to StockSense</h1>
    <p>Access your private retail datasets and business intelligence workspace.</p>
    <form onSubmit={submit}><label>Username<input autoComplete="username" required maxLength={80} value={username} onChange={e=>setUsername(e.target.value)} /></label>
      <label>Password<input type="password" autoComplete="current-password" required maxLength={128} value={password} onChange={e=>setPassword(e.target.value)}/></label>
      {error && <p role="alert" className="session-error">{error}</p>}
      <button disabled={busy} type="submit"><LockKeyhole size={16}/>{busy?'Signing in…':'Sign in'}</button>
    </form><small>Accounts are provisioned by your administrator. Refreshing the browser requires sign-in.</small>
  </section></main>;
}
