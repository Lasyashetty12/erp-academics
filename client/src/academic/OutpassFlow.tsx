import React, { useEffect, useMemo, useRef, useState } from 'react';
import { Bell, Camera, CheckCircle2, Download, ShieldCheck, XCircle } from 'lucide-react';
import { useAuth } from '../context/AuthContext';
import { allStudents, sectionById, Student } from './sampleData';
import { Avatar, Card, Chip, Pill, StatCard } from './ui';
import { Outpass, checksFor, downloadOutpassPdf, fmtDT, loadOutpasses, nextOutpassId, cancelPickup, refreshOutpasses, releaseOutpass, saveOutpasses, sendPickupOtp } from './outpass';
import { compressImage } from './store';

const REASONS = ['Medical / hospital visit', 'Family function', 'Home visit (weekend)', 'Festival leave', 'Parent meeting', 'Personal work (approved by parent)'];
const toLocalInput = (d: Date) => new Date(d.getTime() - d.getTimezoneOffset() * 60000).toISOString().slice(0, 16);

export const OutpassFlow: React.FC = () => {
  const { user } = useAuth();
  const canDecide = ['ADMIN', 'PRINCIPAL', 'HEAD_WARDEN'].includes(user?.role || '');
  const [list, setList] = useState<Outpass[]>(loadOutpasses());
  const [mode, setMode] = useState<'list' | 'new' | 'hub'>('list');
  const [filter, setFilter] = useState<'All' | 'Pending' | 'Approved' | 'Rejected'>('All');
  const [openId, setOpenId] = useState<string | null>(null);
  const [created, setCreated] = useState<Outpass | null>(null);
  const persist = (l: Outpass[]) => { saveOutpasses(l); setList(l); };
  const pending = list.filter((o) => o.status === 'Pending');
  const unseen = list.filter((o) => !o.seen).length;

  if (mode === 'new') return <NewOutpass onCancel={() => setMode('list')} onDone={(o) => { persist([o, ...list]); setOpenId(o.id); setCreated(o); setMode('list'); }} existing={list} createdBy={user?.name || 'Warden'} />;
  if (mode === 'hub') return <OtpHub list={list} onBack={() => setMode('list')} onChanged={(l) => setList(l)} />;

  const shown = list.filter((o) => filter === 'All' || o.status === filter);
  const open = list.find((o) => o.id === openId) || null;
  const decide = (o: Outpass, status: 'Approved' | 'Rejected', note: string) =>
    persist(list.map((x) => (x.id === o.id ? { ...x, status, note, decidedBy: user?.name || 'Head Warden', decidedAt: new Date().toISOString(), seen: true } : x)));
  const markSeen = (id: string) => { if (list.find((o) => o.id === id && !o.seen)) persist(list.map((o) => (o.id === id ? { ...o, seen: true } : o))); };

  return (
    <div className="space-y-5">
      {created && (
        <div className="rounded-3xl bg-emerald-50 border border-emerald-200 p-5 flex flex-col sm:flex-row sm:items-center gap-4">
          <CheckCircle2 className="w-9 h-9 text-emerald-600 shrink-0" />
          <div className="flex-1"><p className="text-sm font-bold text-emerald-900">Outpass {created.id} generated for {created.name}</p><p className="text-xs text-emerald-800 mt-0.5">It is pending. The head warden decides first; the photo and OTP are taken when the parent comes to pick the student up (OTP hub).</p></div>
          <div className="flex gap-2"><button onClick={() => setCreated(null)} className="px-3 py-2.5 rounded-xl border border-emerald-300 text-xs font-semibold text-emerald-800">Close</button></div>
        </div>
      )}
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex gap-2 flex-wrap">{(['All', 'Pending', 'Approved', 'Rejected'] as const).map((f) => <Chip key={f} active={filter === f} onClick={() => setFilter(f)}>{f}{f === 'Pending' ? ` (${pending.length})` : ''}</Chip>)}</div>
        <div className="flex items-center gap-3">
          {canDecide && <span className="inline-flex items-center gap-1.5 text-xs font-semibold text-[#a3161b]" title="New requests waiting for the head warden"><Bell className="w-4 h-4" />{unseen} new</span>}
          <button onClick={() => setMode('hub')} className="px-4 py-2 rounded-xl border border-[#a3161b] text-[#a3161b] text-xs font-semibold">OTP hub · pickups ({list.filter((o) => o.status === 'Approved' && !o.released).length})</button>
          <button onClick={() => setMode('new')} className="px-4 py-2 rounded-xl bg-[#a3161b] text-white text-xs font-semibold">New outpass</button>
        </div>
      </div>

      <div className="grid grid-cols-2 lg:grid-cols-4 gap-3">
        <StatCard label="Total outpasses" value={list.length} tone="slate" />
        <StatCard label="Waiting for head warden" value={pending.length} tone="gold" />
        <StatCard label="Approved" value={list.filter((o) => o.status === 'Approved').length} tone="green" />
        <StatCard label="Rejected" value={list.filter((o) => o.status === 'Rejected').length} />
      </div>

      <div className="grid lg:grid-cols-[360px_1fr] gap-5 items-start">
        <Card title="Requests" className="!p-3">
          {shown.length === 0 ? <p className="text-sm text-slate-500 py-8 text-center">No outpasses yet. Press New outpass, or wait for a parent to ask.</p> : (
            <ul className="space-y-2">
              {shown.map((o) => (
                <li key={o.id}>
                  <button onClick={() => { setOpenId(o.id); if (canDecide) markSeen(o.id); }} className={`w-full text-left flex items-center gap-3 p-2.5 rounded-xl border transition ${openId === o.id ? 'border-[#a3161b] bg-[#fff6f4]' : 'border-[#ece4da] hover:border-[#d9a85a]'}`}>
                    {o.photo ? <img src={o.photo} alt="" className="w-11 h-11 rounded-xl object-cover" /> : <Avatar name={o.name} size={44} square />}
                    <span className="min-w-0 flex-1"><b className="block text-sm text-slate-900 truncate">{o.name}</b><span className="block text-[11px] text-slate-500 truncate">{o.id} · {o.reason}</span></span>
                    <span className="flex flex-col items-end gap-1"><Pill tone={o.status === 'Approved' ? 'green' : o.status === 'Rejected' ? 'red' : 'amber'}>{o.status}</Pill>{!o.seen && <i className="w-2 h-2 rounded-full bg-[#a3161b]" />}</span>
                  </button>
                  <button onClick={() => downloadOutpassPdf(o)} title="Download PDF" className="mt-1 ml-auto flex items-center gap-1 text-[11px] font-semibold text-[#a3161b] hover:underline"><Download className="w-3 h-3" />PDF</button>
                </li>
              ))}
            </ul>
          )}
        </Card>

        {open ? <Detail o={open} canDecide={canDecide} onDecide={decide} /> : <Card><p className="text-sm text-slate-500 py-16 text-center">Select an outpass to check its details.</p></Card>}
      </div>
    </div>
  );
};

const Detail: React.FC<{ o: Outpass; canDecide: boolean; onDecide: (o: Outpass, s: 'Approved' | 'Rejected', note: string) => void }> = ({ o, canDecide, onDecide }) => {
  const [note, setNote] = useState('');
  const checks = checksFor(o);
  const rows: [string, string][] = [['Student', o.name], ['Roll No', o.roll], ['Class', o.section], ['Hostel', `${o.block} · ${o.floor} · ${o.room}`], ['Warden', o.wardenName], ['Reason', o.reason], ['Leaves', fmtDT(o.outAt)], ['Return by', fmtDT(o.returnBy)], ['Parent', o.parentName || '-'], ['Asked by', `${o.createdBy}${o.byParent ? ' (parent)' : ''} · ${fmtDT(o.createdAt)}`], ['Handed over', o.released ? `${fmtDT(o.releasedAt || '')} · by ${o.releasedBy}` : 'Not yet']];
  return (
    <Card title={`${o.id}`} right={<div className="flex items-center gap-2"><Pill tone={o.status === 'Approved' ? 'green' : o.status === 'Rejected' ? 'red' : 'amber'}>{o.status}</Pill><button onClick={() => downloadOutpassPdf(o)} className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-xl border border-[#ded9cf] text-xs font-semibold text-slate-700 hover:text-[#a3161b]"><Download className="w-3.5 h-3.5" />Download PDF</button></div>}>
      <div className="flex flex-col sm:flex-row gap-5">
        {o.photo ? <img src={o.photo} alt="Captured" className="w-36 h-44 rounded-2xl object-cover border border-[#ece4da] self-start" /> : <Avatar name={o.name} size={120} square />}
        <dl className="flex-1 grid gap-1.5 text-sm">{rows.map(([k, v]) => <div key={k} className="flex gap-3"><dt className="w-24 shrink-0 text-slate-500 text-xs pt-0.5">{k}</dt><dd className="font-medium text-slate-900">{v}</dd></div>)}</dl>
      </div>
      <div className="mt-5 rounded-2xl bg-[#fcfaf7] border border-[#ece4da] p-4">
        <p className="text-xs font-bold text-slate-900 mb-2 inline-flex items-center gap-1.5"><ShieldCheck className="w-4 h-4 text-[#a3161b]" />Checks for the head warden</p>
        <ul className="space-y-1.5">{checks.map((c) => <li key={c.label} className="flex items-center gap-2 text-xs text-slate-700">{c.ok ? <CheckCircle2 className="w-4 h-4 text-emerald-600" /> : <XCircle className="w-4 h-4 text-red-500" />}{c.label}</li>)}</ul>
      </div>
      {o.status === 'Pending' && canDecide && (
        <div className="mt-4 flex flex-col sm:flex-row gap-3">
          <input value={note} onChange={(e) => setNote(e.target.value)} placeholder="Note (optional)" className="flex-1 px-3.5 py-2.5 rounded-xl border border-[#ded9cf] text-sm outline-none focus:border-[#c7222a]" />
          <button onClick={() => onDecide(o, 'Rejected', note)} className="px-4 py-2.5 rounded-xl border border-red-200 text-red-700 text-xs font-semibold hover:bg-red-50">Reject</button>
          <button onClick={() => onDecide(o, 'Approved', note)} className="px-4 py-2.5 rounded-xl bg-emerald-600 text-white text-xs font-semibold">Approve</button>
        </div>
      )}
      {o.status === 'Pending' && !canDecide && <p className="mt-4 text-xs text-slate-500">Sent to the head warden. You will see the decision here once it is made.</p>}
      {o.decidedBy && <p className="mt-4 text-xs text-slate-600">{o.status} by <b>{o.decidedBy}</b>{o.note ? ` · ${o.note}` : ''}</p>}
    </Card>
  );
};

// ---------- new outpass: only the student, the reason and the times ----------
const norm = (t: string) => t.toLowerCase().replace(/\s+/g, '');
export const studentMatches = (s: Student, q: string) => {
  const n = norm(q);
  const sec = sectionById(s.sectionId)?.title || '';
  return [s.name, s.roll, sec, s.fatherName, s.hostel?.room || ''].some((v) => norm(v || '').includes(n));
};

const NewOutpass: React.FC<{ onCancel: () => void; onDone: (o: Outpass) => void; existing: Outpass[]; createdBy: string }> = ({ onCancel, onDone, existing, createdBy }) => {
  const hostelers = useMemo(() => allStudents().filter((s) => s.boarder && s.active), []);
  const [q, setQ] = useState('');
  const [stu, setStu] = useState<Student | null>(null);
  const [reason, setReason] = useState(REASONS[0]);
  const now = new Date();
  const [outAt, setOutAt] = useState(toLocalInput(new Date(now.getTime() + 30 * 60000)));
  const [retBy, setRetBy] = useState(toLocalInput(new Date(now.getTime() + 26 * 3600000)));
  const matches = q.trim().length >= 1 ? hostelers.filter((s) => studentMatches(s, q)).slice(0, 8) : hostelers.slice(0, 8);
  const ok = !!stu && +new Date(retBy) > +new Date(outAt);

  const finish = () => {
    if (!stu) return;
    const sec = sectionById(stu.sectionId)!;
    onDone({
      id: nextOutpassId(existing), studentId: stu.id, name: stu.name, roll: stu.roll, section: sec.title, block: stu.hostel?.block || '', floor: stu.hostel?.floor || '', room: stu.hostel?.room || '',
      wardenName: stu.warden?.name || '-', parentPhone: stu.phone, reason, destination: '', outAt: new Date(outAt).toISOString(), returnBy: new Date(retBy).toISOString(),
      guardian: stu.fatherName, guardianPhone: '', photo: '', otpVerified: false, createdAt: new Date().toISOString(), createdBy, status: 'Pending', seen: false,
    });
  };

  return (
    <div className="space-y-5 max-w-3xl">
      <div className="flex items-center gap-2 text-xs">
        <span className="px-3 py-1.5 rounded-full font-semibold bg-[#a3161b] text-white">New outpass</span>
        <button onClick={onCancel} className="ml-auto text-slate-500 hover:text-[#a3161b] font-semibold">Cancel</button>
      </div>
      <Card title="Outpass details">
        {!stu ? (
          <div>
            <input autoFocus value={q} onChange={(e) => setQ(e.target.value)} placeholder="Search a hostel student by name, register number, class or room" className="w-full px-3.5 py-2.5 rounded-xl border border-[#ded9cf] text-sm outline-none focus:border-[#c7222a]" />
            <ul className="mt-2 space-y-1">
              {matches.map((s) => <li key={s.id}><button onClick={() => setStu(s)} className="w-full flex items-center gap-3 p-2 rounded-xl hover:bg-[#fff6f4] text-left"><Avatar name={s.name} pid={s.id} size={36} /><span className="text-sm"><b>{s.name}</b> <span className="text-slate-500 text-xs">· {sectionById(s.sectionId)?.title} · Reg {s.roll}{s.hostel ? ` · ${s.hostel.room}` : ' · no room yet'}</span></span></button></li>)}
              {matches.length === 0 && <li className="text-xs text-slate-500 px-2 py-3">No hostel student matches “{q}”.</li>}
            </ul>
          </div>
        ) : (
          <div className="space-y-4">
            <div className="flex items-center gap-3 p-3 rounded-2xl bg-[#fcfaf7] border border-[#ece4da]">
              <Avatar name={stu.name} pid={stu.id} size={48} square />
              <div className="flex-1 text-sm"><b>{stu.name}</b><p className="text-xs text-slate-500">{sectionById(stu.sectionId)?.title} · Reg {stu.roll}</p><p className="text-xs text-slate-500">{stu.hostel ? `${stu.hostel.block} · ${stu.hostel.floor} · ${stu.hostel.room}` : 'No room allocated yet'}</p></div>
              <button onClick={() => setStu(null)} className="text-xs font-semibold text-[#a3161b]">Change</button>
            </div>
            <div className="grid sm:grid-cols-2 gap-4">
              <label className="text-xs text-slate-500 sm:col-span-2">Reason<select value={reason} onChange={(e) => setReason(e.target.value)} className="mt-1 w-full px-3 py-2.5 rounded-xl border border-[#ded9cf] bg-white text-sm text-slate-900">{REASONS.map((r) => <option key={r}>{r}</option>)}</select></label>
              <label className="text-xs text-slate-500">Leaves at<input type="datetime-local" value={outAt} onChange={(e) => setOutAt(e.target.value)} className="mt-1 w-full px-3 py-2.5 rounded-xl border border-[#ded9cf] text-sm text-slate-900" /></label>
              <label className="text-xs text-slate-500">Returns by<input type="datetime-local" value={retBy} onChange={(e) => setRetBy(e.target.value)} className="mt-1 w-full px-3 py-2.5 rounded-xl border border-[#ded9cf] text-sm text-slate-900" /></label>
            </div>
            {+new Date(retBy) <= +new Date(outAt) && <p className="text-xs text-red-600">Return time must be after the leaving time.</p>}
            <p className="text-xs text-slate-500">It goes to the head warden as <b>Pending</b>. The photo and OTP are taken later, when the parent comes to take the student.</p>
            <div className="flex justify-end"><button disabled={!ok} onClick={finish} className="px-5 py-2.5 rounded-xl bg-[#a3161b] text-white text-xs font-semibold disabled:opacity-40">Send to head warden</button></div>
          </div>
        )}
      </Card>
    </div>
  );
};

const Step: React.FC<{ n: number; title: string; ok: boolean; children: React.ReactNode }> = ({ n, title, ok, children }) => (
  <section className="rounded-2xl border border-[#ece4da] bg-[#fcfaf7] p-4">
    <h4 className="flex items-center gap-2 text-xs font-bold text-slate-900"><span className={`w-5 h-5 rounded-full inline-flex items-center justify-center text-[11px] text-white ${ok ? 'bg-emerald-600' : 'bg-[#a3161b]'}`}>{ok ? '✓' : n}</span>{title}</h4>
    <div className="mt-3">{children}</div>
  </section>
);


// ---------- OTP hub: the parent has come; the warden takes the photo, sends the code, enters it ----------
const OtpHub: React.FC<{ list: Outpass[]; onBack: () => void; onChanged: (l: Outpass[]) => void }> = ({ list, onBack, onChanged }) => {
  const ready = list.filter((o) => o.status === 'Approved' && !o.released);
  const done = list.filter((o) => o.released).slice(0, 8);
  const [pick, setPick] = useState<string | null>(ready[0]?.id ?? null);
  const o = ready.find((x) => x.id === pick) || null;
  const [photo, setPhoto] = useState('');
  const [code, setCode] = useState('');
  const [sentTo, setSentTo] = useState<string | null>(null);
  const [devCode, setDevCode] = useState<string | null>(null);
  const [expiresAt, setExpiresAt] = useState<number | null>(null);
  const [now, setNow] = useState(Date.now());
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState('');
  const reset = () => { setPhoto(''); setCode(''); setSentTo(null); setDevCode(null); setExpiresAt(null); setErr(''); };
  useEffect(() => { reset(); if (o?.otpSent) setSentTo('the parent'); }, [pick]); // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => { const t = setInterval(() => setNow(Date.now()), 1000); return () => clearInterval(t); }, []);
  // Seconds left on the code (null when it was sent before this screen opened: the service still enforces its own expiry).
  const left = expiresAt ? Math.max(0, Math.ceil((expiresAt - now) / 1000)) : null;
  const expired = left === 0;
  const resendIn = expiresAt ? Math.max(0, 60 - (600 - Math.max(0, Math.ceil((expiresAt - now) / 1000)))) : 0;

  const send = async () => {
    if (!o) return;
    setBusy(true); setErr(''); setCode('');
    try { const r = await sendPickupOtp(o.id); setSentTo(r.to); setDevCode(r.devCode ?? null); setExpiresAt(Date.now() + r.expiresIn * 1000); } catch (e) { setErr((e as Error).message || 'Could not send the OTP'); } finally { setBusy(false); }
  };
  const cancel = async () => {
    if (o && sentTo) { try { await cancelPickup(o.id); onChanged(await refreshOutpasses()); } catch { /* the code just expires on its own */ } }
    reset();
  };
  const release = async () => {
    if (!o) return;
    setBusy(true); setErr('');
    try {
      const r = await releaseOutpass(o.id, code, photo);
      onChanged(await refreshOutpasses());
      downloadOutpassPdf(r.outpass);
      setPick(null);
    } catch (e) { setErr((e as Error).message || 'Could not hand the student over'); } finally { setBusy(false); }
  };
  const mmss = (n: number) => `${String(Math.floor(n / 60)).padStart(2, '0')}:${String(n % 60).padStart(2, '0')}`;
  const canVerify = !busy && !!photo && code.length >= 4 && !!sentTo && !expired;
  return (
    <div className="space-y-5">
      <div className="flex items-center gap-2 text-xs"><span className="px-3 py-1.5 rounded-full font-semibold bg-[#a3161b] text-white">OTP hub</span><button onClick={onBack} className="ml-auto text-slate-500 hover:text-[#a3161b] font-semibold">Back to outpasses</button></div>
      <div className="grid lg:grid-cols-[300px_1fr] gap-5 items-start">
        <Card title={`Waiting for pickup (${ready.length})`} className="!p-3">
          {ready.length === 0 ? <p className="text-sm text-slate-500 py-8 text-center">Nobody is waiting. Outpasses appear here once the head warden approves them.</p> : (
            <ul className="space-y-2">{ready.map((x) => (
              <li key={x.id}><button onClick={() => setPick(x.id)} className={`w-full text-left flex items-center gap-3 p-2.5 rounded-xl border transition ${pick === x.id ? 'border-[#a3161b] bg-[#fff6f4]' : 'border-[#ece4da] hover:border-[#d9a85a]'}`}>
                <Avatar name={x.name} size={40} square /><span className="min-w-0 flex-1"><b className="block text-sm text-slate-900 truncate">{x.name}</b><span className="block text-[11px] text-slate-500 truncate">{x.id} · leaves {fmtDT(x.outAt)}</span></span></button></li>
            ))}</ul>
          )}
        </Card>
        {o ? (
          <Card title={`Hand over ${o.name}`} right={<button onClick={cancel} className="px-3 py-1.5 rounded-xl border border-[#ded9cf] text-xs font-semibold text-slate-700 hover:text-[#a3161b]">Cancel</button>}>
            <div className="space-y-4">
              <div className="text-sm text-slate-700"><b>{o.name}</b> · {o.section} · {o.room || 'no room'}<br /><span className="text-xs text-slate-500">Parent: {o.parentName || '-'} · leaves {fmtDT(o.outAt)} · back by {fmtDT(o.returnBy)}</span></div>
              <div className="grid md:grid-cols-[240px_1fr] gap-4 items-start">
                <Step n={1} title="Photo of the person picking up" ok={!!photo}>
                  <PhotoStep inline photo={photo} onPhoto={setPhoto} />
                </Step>
                <div className="space-y-4">
                  <Step n={2} title="Send the OTP to the parent" ok={!!sentTo && !expired}>
                    <div className="flex flex-wrap items-center gap-3">
                      <button disabled={busy || (!!sentTo && !expired && resendIn > 0)} onClick={send} className="px-4 py-2.5 rounded-xl border border-[#a3161b] text-[#a3161b] text-xs font-semibold disabled:opacity-40">{sentTo ? (expired ? 'Send a new OTP' : resendIn > 0 ? `Send again in ${resendIn}s` : 'Send again') : 'Send OTP to the parent'}</button>
                      {sentTo && !expired && <span className="text-xs text-slate-600">Sent to {sentTo}. The parent reads it on their <b>Home</b> or <b>Outpass</b> page.</span>}
                      {left !== null && <span className={`text-xs font-bold ${expired ? 'text-red-600' : 'text-slate-700'}`}>{expired ? 'Expired' : `Valid ${mmss(left)}`}</span>}
                    </div>
                    {devCode && !expired && <p className="mt-2 text-xs rounded-xl bg-[#fff8e8] border border-[#f0dcae] text-[#7a5410] px-3 py-2">Test mode (no OTP service key on the server): the code is <b className="tracking-widest text-sm">{devCode}</b></p>}
                  </Step>
                  <Step n={3} title="Enter the code and hand over" ok={false}>
                    <input value={code} onChange={(e) => setCode(e.target.value.replace(/\D/g, '').slice(0, 8))} placeholder="Enter OTP" inputMode="numeric" disabled={!sentTo || expired} className="w-44 px-4 py-3 rounded-xl border border-[#ded9cf] text-lg tracking-[0.3em] text-center outline-none focus:border-[#c7222a] disabled:bg-slate-50" />
                    {expired && <p className="mt-2 text-xs text-red-600">This code has expired and is no longer accepted. Send a new one.</p>}
                    {err && <p className="mt-2 text-xs text-red-600">{err}</p>}
                    <div className="mt-4 flex flex-wrap justify-end gap-2">
                      <button onClick={cancel} className="px-4 py-2.5 rounded-xl border border-[#ded9cf] text-xs font-semibold text-slate-700">Cancel</button>
                      <button disabled={!canVerify} onClick={release} className="px-5 py-2.5 rounded-xl bg-emerald-600 text-white text-xs font-semibold disabled:opacity-40">Verify and hand over</button>
                    </div>
                  </Step>
                </div>
              </div>
            </div>
          </Card>
        ) : <Card><p className="text-sm text-slate-500 py-16 text-center">Select a student to hand over.</p></Card>}
      </div>
      {done.length > 0 && <Card title="Recently handed over"><ul className="divide-y divide-[#f3ede6]">{done.map((x) => <li key={x.id} className="py-2 flex items-center gap-3 text-xs">{x.photo ? <img src={x.photo} alt="" className="w-9 h-9 rounded-lg object-cover" /> : <Avatar name={x.name} size={36} square />}<span className="flex-1"><b className="text-slate-900">{x.name}</b> · {x.id}</span><span className="text-slate-500">{fmtDT(x.releasedAt || '')} · {x.releasedBy}</span></li>)}</ul></Card>}
    </div>
  );
};

const PhotoStep: React.FC<{ photo: string; onPhoto: (p: string) => void; inline?: boolean }> = ({ photo, onPhoto }) => {
  const video = useRef<HTMLVideoElement>(null); const stream = useRef<MediaStream | null>(null); const file = useRef<HTMLInputElement>(null);
  const [cam, setCam] = useState<'idle' | 'on' | 'denied'>('idle');
  const stop = () => { stream.current?.getTracks().forEach((t) => t.stop()); stream.current = null; };
  const start = async () => {
    try { const s = await navigator.mediaDevices.getUserMedia({ video: { facingMode: 'user' }, audio: false }); stream.current = s; setCam('on'); setTimeout(() => { if (video.current) { video.current.srcObject = s; video.current.play().catch(() => {}); } }, 50); }
    catch { setCam('denied'); }
  };
  useEffect(() => () => stop(), []);
  const snap = () => {
    const v = video.current; if (!v) return; const c = document.createElement('canvas'); const k = Math.min(1, 480 / v.videoWidth);
    c.width = v.videoWidth * k; c.height = v.videoHeight * k; c.getContext('2d')!.drawImage(v, 0, 0, c.width, c.height); onPhoto(c.toDataURL('image/jpeg', 0.8)); stop(); setCam('idle');
  };
  return (
    <div>
      <div className="flex flex-col gap-3 items-start">
        <div className="w-full max-w-[200px] aspect-[3/4] rounded-2xl overflow-hidden bg-slate-100 border border-[#ece4da] flex items-center justify-center text-slate-500 text-xs text-center">
          {photo ? <img src={photo} alt="Captured" className="w-full h-full object-cover" /> : cam === 'on' ? <video ref={video} muted playsInline className="w-full h-full object-cover -scale-x-100" /> : <span className="px-4">No photo yet</span>}
        </div>
        <div className="space-y-3 text-sm">
          <p className="text-slate-600">Take a photo of the parent or guardian who is taking the student.</p>
          <div className="flex flex-wrap gap-2">
            {cam === 'on' ? <button onClick={snap} className="inline-flex items-center gap-1.5 px-4 py-2.5 rounded-xl bg-[#a3161b] text-white text-xs font-semibold"><Camera className="w-4 h-4" />Capture</button>
              : <button onClick={() => { onPhoto(''); start(); }} className="inline-flex items-center gap-1.5 px-4 py-2.5 rounded-xl bg-[#a3161b] text-white text-xs font-semibold"><Camera className="w-4 h-4" />{photo ? 'Retake' : 'Open camera'}</button>}
            <button onClick={() => file.current?.click()} className="px-4 py-2.5 rounded-xl border border-[#ded9cf] text-xs font-semibold text-slate-700">Use phone camera / upload</button>
            <input ref={file} type="file" accept="image/*" capture="user" hidden onChange={async (e) => { const f = e.target.files?.[0]; if (f) { try { onPhoto(await compressImage(f, 480)); } catch { /* ignore */ } } e.target.value = ''; }} />
          </div>
          {cam === 'denied' && <p className="text-xs text-red-600">Camera is blocked or not available. Allow camera access, or use the phone camera / upload button.</p>}
        </div>
      </div>
    </div>
  );
};
