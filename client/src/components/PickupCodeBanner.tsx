import React, { useEffect, useState } from 'react';
import { apiFetch } from '../services/api';

interface Code { code: string; expiresIn: number; label: string }

/** The pickup code the warden sent to this parent, with a countdown. Disappears once it expires. */
export const PickupCodeBanner: React.FC = () => {
  const [codes, setCodes] = useState<Code[]>([]);
  const [left, setLeft] = useState(0);
  useEffect(() => {
    let live = true;
    const poll = () => document.hidden ? undefined : apiFetch<{ codes: Code[] }>('/gate-pass/my-codes').then((r) => { if (live) { setCodes(r.codes); setLeft(r.codes[0]?.expiresIn ?? 0); } }).catch(() => { /* try again next time */ });
    poll();
    const t = setInterval(poll, 10000);
    return () => { live = false; clearInterval(t); };
  }, []);
  useEffect(() => {
    if (left <= 0) return;
    const t = setTimeout(() => setLeft((n) => n - 1), 1000);
    return () => clearTimeout(t);
  }, [left]);
  if (!codes.length || left <= 0) return null;
  const mm = String(Math.floor(left / 60)).padStart(2, '0');
  const ss = String(left % 60).padStart(2, '0');
  return (
    <div className="rounded-3xl border-2 border-[#a3161b] bg-[#fff6f4] p-5 text-center">
      <p className="text-xs font-semibold text-[#a3161b] uppercase tracking-wide">Pickup code · tell it to the warden</p>
      <p className="mt-1 text-4xl font-extrabold tracking-[0.35em] text-slate-900">{codes[0].code}</p>
      <p className="mt-1 text-xs text-slate-500">Valid for {mm}:{ss}. Do not share it with anyone else.</p>
    </div>
  );
};
