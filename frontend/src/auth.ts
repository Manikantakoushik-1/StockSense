export interface Account { id: string; username: string; role: 'admin' | 'member' }
const BASE = (import.meta.env.VITE_API_BASE_URL || 'http://localhost:8000/api/v1').replace(/\/$/, '');
// Keep bearer credentials in memory only. A full reload requires sign-in.
let token: string | null = null;
const listeners = new Set<() => void>();
export function onSessionExpired(listener: () => void) { listeners.add(listener); return () => { listeners.delete(listener); }; }
function clearSession() { token = null; for (const listener of listeners) listener(); }
export async function authFetch(input: string, init: RequestInit = {}): Promise<Response> {
  const current = token;
  const headers = new Headers(init.headers);
  if (current) headers.set('Authorization', `Bearer ${current}`);
  const response = await fetch(input, { ...init, headers, cache: 'no-store' });
  if (response.status === 401 && current && token === current) clearSession();
  return response;
}
async function json<T>(response: Response): Promise<T> {
  const body = await response.json().catch(() => null);
  if (!response.ok) throw new Error(typeof body?.detail === 'string' ? body.detail : `Request failed (${response.status}).`);
  return body as T;
}
export async function login(username: string, password: string): Promise<Account> {
  const response = await fetch(`${BASE}/auth/login`, { method:'POST', headers:{'Content-Type':'application/json'}, body: JSON.stringify({username,password}), cache:'no-store' });
  const result = await json<{access_token:string; user:Account}>(response);
  token = result.access_token; return result.user;
}
export async function logout(): Promise<void> {
  try { const response = await authFetch(`${BASE}/auth/logout`, {method:'POST'}); if (!response.ok && response.status !== 401) throw new Error('Server sign-out failed. The token may remain valid until expiry.'); }
  finally { clearSession(); }
}
export async function createMember(username: string, password: string): Promise<Account> {
  return json<Account>(await authFetch(`${BASE}/auth/users`, {method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify({username,password})}));
}
