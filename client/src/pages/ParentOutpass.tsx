import React, { useCallback, useEffect, useState } from 'react';
import { apiFetch } from '../services/api';
import { Outpass, fmtDT } from '../academic/outpass';
import { Card, Empty, Pill } from '../academic/ui';
import { PickupCodeBanner } from '../components/PickupCodeBanner';

interface Child { id: string; name: string; section: string; roll: string; hostel: boolean; block: string; floor: string; room: string; warden: string }

const REASONS = ['Medical / hospital visit', 'Family function', 'Home visit (weekend)', 'Festival leave', 'Parent meeting', 'Personal work'];
const toLocalInput = (d: Date) => new Date(d.getTime() - d.getTimezoneOffset() * 60000).toISOString().slice(0, 16);

/** A parent asks for an outpass for their hostel child and follows its decision. The photo and OTP are taken at pickup. */
export const ParentOutpass: React.FC = () => {
  const [children, setChildren] = useState<Child[] | null>(null);
  const [list, setList] = useState<Outpass[]>([]);
  const [error, setError] = useState('');
  const [childId, setChildId] = useState('');
  const [reason, setReason] = useState(REASONS[0]);
  const now = new Date();
  const [outAt, setOutAt] = useState(toLocalInput(new Date(now.getTime() + 3600000)));
  const [retBy, setRetBy] = useState(toLocalInput(new Date(now.getTime() + 26 * 3600000)));
  const [busy, setBusy] = useState(false);
  const [note, setNote] = useState('');

  const load = useCallback(async () => {
    try {
      const [c, o] = await Promise.all([
        apiFetch<{ children: Child[] }>('/gate-pass/my-children'),
        apiFetch<{ outpasses: Outpass[] }>('/gate-pass/outpasses'),
      ]);
      setChildren(c.children);
      setList(o.outpasses);
      setChildId((cur) => cur || c.children.find((x) => x.hostel)?.id || '');
    } catch (e) { setError((e as Error).message || 'Could not load'); }
  }, []);
  useEffect(() => { load(); }, [load]);

  const hostelKids = (children ?? []).filter((c) => c.hostel);
  const ok = !!childId && +new Date(retBy) > +new Date(outAt);
  const send = async () => {
    setBusy(true); setError(''); setNote('');
    try {
      await apiFetch('/gate-pass/outpasses', { method: 'PUT', body: JSON.stringify({ outpasses: [{ id: '', studentId: childId, reason, outAt: new Date(outAt).toISOString(), returnBy: new Date(retBy).toISOString() }] }) });
      setNote('Request sent to the head warden. You will be notified when it is decided.');
      await load();
    } catch (e) { setError((e as Error).message || 'Could not send the request'); } finally { setBusy(false); }
  };

  if (children === null && !error) return <Card><p className="text-sm text-slate-500 py-8 text-center">Loading…</p></Card>;
  return (
    <div className="space-y-5 max-w-3xl mx-auto">
      {error && <p className="text-sm text-red-600">{error}</p>}
      <PickupCodeBanner />
      {hostelKids.length === 0 ? (
        <Card><Empty text="No hostel student is linked to your account yet. Ask the hostel office to link your child to your parent account." /></Card>
      ) : (
        <Card title="Ask for an outpass">
          <div className="grid sm:grid-cols-2 gap-4">
            <label className="text-xs text-slate-500">Child
              <select value={childId} onChange={(e) => setChildId(e.target.value)} className="mt-1 w-full px-3 py-2.5 rounded-xl border border-[#ded9cf] bg-white text-sm text-slate-900">
                {hostelKids.map((c) => <option key={c.id} value={c.id}>{c.name} · {c.section}</option>)}
              </select>
            </label>
            <label className="text-xs text-slate-500">Reason
              <select value={reason} onChange={(e) => setReason(e.target.value)} className="mt-1 w-full px-3 py-2.5 rounded-xl border border-[#ded9cf] bg-white text-sm text-slate-900">{REASONS.map((r) => <option key={r}>{r}</option>)}</select>
            </label>
            <label className="text-xs text-slate-500">Taking them out at<input type="datetime-local" value={outAt} onChange={(e) => setOutAt(e.target.value)} className="mt-1 w-full px-3 py-2.5 rounded-xl border border-[#ded9cf] text-sm text-slate-900" /></label>
            <label className="text-xs text-slate-500">Bringing them back by<input type="datetime-local" value={retBy} onChange={(e) => setRetBy(e.target.value)} className="mt-1 w-full px-3 py-2.5 rounded-xl border border-[#ded9cf] text-sm text-slate-900" /></label>
          </div>
          <p className="mt-3 text-xs text-slate-500">When you come to the hostel, the warden will take your photo and send an OTP to your registered phone. Please keep it ready.</p>
          {note && <p className="mt-2 text-xs text-emerald-700">{note}</p>}
          <div className="mt-4 flex justify-end"><button disabled={!ok || busy} onClick={send} className="px-5 py-2.5 rounded-xl bg-[#a3161b] text-white text-xs font-semibold disabled:opacity-40">{busy ? 'Sending…' : 'Send request'}</button></div>
        </Card>
      )}
      <Card title="My requests">
        {list.length === 0 ? <Empty text="No requests yet." /> : (
          <ul className="divide-y divide-[#f3ede6]">
            {list.map((o) => (
              <li key={o.id} className="py-3 flex items-start gap-3">
                <span className="min-w-0 flex-1 text-sm"><b className="text-slate-900">{o.name}</b> <span className="text-xs text-slate-500">· {o.id}</span>
                  <span className="block text-xs text-slate-500">{o.reason} · leaves {fmtDT(o.outAt)} · back by {fmtDT(o.returnBy)}</span>
                  {o.decidedBy && <span className="block text-xs text-slate-600">{o.status} by {o.decidedBy}{o.note ? ` · ${o.note}` : ''}</span>}
                  {o.released && <span className="block text-xs text-emerald-700">Handed over {fmtDT(o.releasedAt || '')}</span>}</span>
                <Pill tone={o.status === 'Approved' ? 'green' : o.status === 'Rejected' ? 'red' : 'amber'}>{o.released ? 'Picked up' : o.status}</Pill>
              </li>
            ))}
          </ul>
        )}
      </Card>
    </div>
  );
};
