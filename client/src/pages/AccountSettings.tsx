import React, { useEffect, useState } from 'react';
import { KeyRound, Mail } from 'lucide-react';
import { Card, PhotoBox } from '../academic/ui';
import { useAuth, User } from '../context/AuthContext';
import { apiFetch, setCsrfToken } from '../services/api';
import { showToast } from '../utils/toast';

const field = 'mt-1.5 w-full px-3 py-2.5 rounded-xl border border-[#ded9cf] bg-white text-sm text-slate-900 focus:outline-none focus:border-[#a3161b]';
const mainButton = 'inline-flex items-center justify-center gap-2 px-4 py-2.5 rounded-xl bg-[#a3161b] text-white text-xs font-bold disabled:opacity-50';
const otherButton = 'inline-flex items-center justify-center gap-2 px-4 py-2.5 rounded-xl border border-[#a3161b] text-[#a3161b] text-xs font-bold hover:bg-[#fff6f4] disabled:opacity-50';
const label = 'block text-xs font-semibold text-slate-700';

const Problem: React.FC<{ text: string }> = ({ text }) => (text ? <p role="alert" className="text-sm font-semibold text-red-700">{text}</p> : null);

/** The signed-in admin's own photo, name, username, email and password. */
export const AccountSettings: React.FC = () => {
  const { user, updateMe } = useAuth();
  if (!user) return null;
  return (
    <div className="space-y-5">
      <Card title="Photo">
        <div className="flex items-center gap-4">
          <div className="flex shrink-0 rounded-2xl bg-[#8f1218]">
            <PhotoBox name={user.name} src={user.avatar_url} uploadTo="/people/me/photo" onUploaded={(url) => updateMe({ avatar_url: url })} size={96} />
          </div>
          <p className="text-sm text-slate-600">Click the box to choose a photo. Use a JPG, PNG or WEBP.</p>
        </div>
      </Card>
      <DetailsCard user={user} onSaved={updateMe} />
      <PasswordCard email={user.email || ''} />
    </div>
  );
};

const DetailsCard: React.FC<{ user: User; onSaved: (patch: Partial<User>) => void }> = ({ user, onSaved }) => {
  const saved = { name: user.name, username: user.username, email: user.email || '' };
  const [form, setForm] = useState(saved);
  const [password, setPassword] = useState('');
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);
  const changed = { name: form.name.trim() !== saved.name, username: form.username.trim().toLowerCase() !== saved.username, email: form.email.trim().toLowerCase() !== saved.email.toLowerCase() };
  const needsPassword = changed.username || changed.email;

  const save = async (e: React.FormEvent) => {
    e.preventDefault();
    setError('');
    setBusy(true);
    try {
      const body: Record<string, string> = {};
      (['name', 'username', 'email'] as const).forEach((k) => { if (changed[k]) body[k] = form[k]; });
      if (needsPassword) body.current_password = password;
      const res = await apiFetch<{ user: User }>('/auth/account', { method: 'PUT', body: JSON.stringify(body) });
      const next = { name: res.user.name, username: res.user.username, email: res.user.email || '' };
      onSaved(next);
      setForm(next);
      setPassword('');
      showToast('Your details are saved.', 'success');
    } catch (err: any) {
      setError(err?.message || 'Could not save your details.');
    } finally {
      setBusy(false);
    }
  };

  return (
    <Card title="Your details">
      <form onSubmit={save} className="space-y-4">
        <div className="grid sm:grid-cols-2 gap-4">
          <label className={label}>Name<input value={form.name} maxLength={128} autoComplete="name" onChange={(e) => setForm({ ...form, name: e.target.value })} className={field} /></label>
          <label className={label}>Username<input value={form.username} maxLength={64} autoComplete="username" autoCapitalize="none" spellCheck={false} onChange={(e) => setForm({ ...form, username: e.target.value })} className={field} /></label>
          <label className={label}>Gmail (password codes are sent here)<input type="email" value={form.email} maxLength={128} autoComplete="email" onChange={(e) => setForm({ ...form, email: e.target.value })} className={field} /></label>
          {needsPassword && (
            <label className={label}>Current password, to confirm it is you<input type="password" value={password} autoComplete="current-password" onChange={(e) => setPassword(e.target.value)} className={field} /></label>
          )}
        </div>
        <Problem text={error} />
        <button type="submit" disabled={busy || !(changed.name || needsPassword) || (needsPassword && !password)} className={mainButton}>{busy ? 'Saving…' : 'Save details'}</button>
      </form>
    </Card>
  );
};

const PasswordCard: React.FC<{ email: string }> = ({ email }) => {
  const [sent, setSent] = useState('');
  const [wait, setWait] = useState(0);
  const [code, setCode] = useState('');
  const [password, setPassword] = useState('');
  const [again, setAgain] = useState('');
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);

  useEffect(() => { setSent(''); setWait(0); setCode(''); }, [email]); // a code for the old address no longer works
  useEffect(() => {
    if (!wait) return;
    const timer = setTimeout(() => setWait(wait - 1), 1000);
    return () => clearTimeout(timer);
  }, [wait]);

  const run = async (job: () => Promise<void>) => {
    setError('');
    setBusy(true);
    try { await job(); } catch (err: any) { setError(err?.message || 'Something went wrong. Please try again.'); } finally { setBusy(false); }
  };
  const sendCode = () => run(async () => {
    const res = await apiFetch<{ message: string; resend_after: number }>('/auth/password/code', { method: 'POST' });
    setSent(res.message);
    setWait(res.resend_after);
    setCode('');
  });
  const change = (e: React.FormEvent) => {
    e.preventDefault();
    if (password !== again) return setError('The two passwords are not the same.');
    run(async () => {
      const res = await apiFetch<{ csrfToken: string }>('/auth/password', { method: 'PUT', body: JSON.stringify({ code, new_password: password }) });
      setCsrfToken(res.csrfToken);
      setSent('');
      setCode('');
      setPassword('');
      setAgain('');
      showToast('Password changed. Other devices are signed out.', 'success');
    });
  };

  return (
    <Card title="Change password">
      {!email ? (
        <p className="text-sm text-slate-600">Add your Gmail above and save it first. We send a code there before the password can change.</p>
      ) : !sent ? (
        <div className="space-y-3">
          <p className="text-sm text-slate-600">We will send a 6-digit code to <b className="break-all">{email}</b>.</p>
          <Problem text={error} />
          <button type="button" onClick={sendCode} disabled={busy} className={mainButton}><Mail className="w-3.5 h-3.5" /> {busy ? 'Sending…' : 'Send code'}</button>
        </div>
      ) : (
        <form onSubmit={change} className="space-y-4">
          <p role="status" className="text-sm text-slate-700 bg-[#faf8f5] rounded-xl p-3">{sent}</p>
          <div className="grid sm:grid-cols-3 gap-4">
            <label className={label}>6-digit code<input value={code} inputMode="numeric" autoComplete="one-time-code" maxLength={6} onChange={(e) => setCode(e.target.value.replace(/\D/g, ''))} className={field} /></label>
            <label className={label}>New password<input type="password" value={password} autoComplete="new-password" onChange={(e) => setPassword(e.target.value)} className={field} /></label>
            <label className={label}>New password again<input type="password" value={again} autoComplete="new-password" onChange={(e) => setAgain(e.target.value)} className={field} /></label>
          </div>
          <p className="text-xs text-slate-500">Use at least 8 characters, not only numbers.</p>
          <Problem text={error} />
          <div className="flex flex-wrap gap-2">
            <button type="submit" disabled={busy || code.length !== 6 || !password || !again} className={mainButton}><KeyRound className="w-3.5 h-3.5" /> {busy ? 'Saving…' : 'Change password'}</button>
            <button type="button" onClick={sendCode} disabled={busy || wait > 0} className={otherButton}>{wait > 0 ? `Send again in ${wait}s` : 'Send code again'}</button>
          </div>
        </form>
      )}
    </Card>
  );
};
