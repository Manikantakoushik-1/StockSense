import { useState } from 'react';
import type { FormEvent } from 'react';
import { LogOut, UserPlus } from 'lucide-react';
import { createMember } from './auth';
import type { Account } from './auth';
export function AccountPanel({account,onLogout}:{account:Account;onLogout:()=>void}) {
  const [username,setUsername]=useState(''); const [password,setPassword]=useState(''); const [message,setMessage]=useState(''); const [busy,setBusy]=useState(false);
  async function add(event:FormEvent){event.preventDefault();setBusy(true);setMessage('');try{const member=await createMember(username,password);setMessage(`Member ${member.username} created. Their workspace starts empty.`);setUsername('');setPassword('');}catch(e){setMessage(e instanceof Error?e.message:'Unable to create account.');}finally{setBusy(false);}}
  return <section className="panel session-settings"><span className="session-kicker">PLATFORM ENGINEERING</span><h1>Account & security</h1><p>Signed in as <strong>{account.username}</strong> · {account.role}</p><p>Datasets, inventory operations and forecast jobs are isolated by account.</p>
    {account.role==='admin' && <form onSubmit={add}><h2>Create member account</h2><label>Username<input required minLength={3} maxLength={80} autoComplete="off" value={username} onChange={e=>setUsername(e.target.value)}/></label><label>Initial password<input required minLength={12} maxLength={128} type="password" autoComplete="new-password" value={password} onChange={e=>setPassword(e.target.value)}/></label><button type="submit" disabled={busy}><UserPlus size={16}/> {busy?'Creating…':'Create member'}</button><p role="status">{message}</p></form>}
    <button type="button" onClick={onLogout}><LogOut size={16}/> Sign out</button></section>;
}
