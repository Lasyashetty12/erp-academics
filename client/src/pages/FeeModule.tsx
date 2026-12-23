import React, { useCallback, useEffect, useMemo, useState } from 'react';
import { Pencil, Plus, Receipt, Trash2, X } from 'lucide-react';
import { apiFetch } from '../services/api';
import { useAuth } from '../context/AuthContext';
import { showToast } from '../utils/toast';
import { Card, Chip, Empty, Pill, StatCard, TabBar } from '../academic/uiPeople';
import { DateInput } from '../components/DateInput';

// Fee setting and collection. The office sets fee heads per standard (optionally one batch, or hostel
// residents only) and records payments; a student sees their own fees and receipts.

interface Head { id: string; standard: string; batch_id: string | null; batch_name: string | null; name: string; amount: number; due_date: string | null; residents_only: boolean }
interface HeadRow extends Head { paid: number; due: number }
interface Payment { id: string; receipt_number: string; head_id: string | null; head_name: string; amount: number; mode: string; paid_on: string; recorded_by_name: string }
interface Summary { student_id: string; name: string; register_number: string; section_name: string; residence_status: string; total: number; paid: number; due: number; heads: HeadRow[]; payments: Payment[] }
interface Options { standards: { id: string; name: string }[]; batches: { id: string; name: string }[]; sections: { id: string; name: string; standard: string }[]; modes: string[] }
interface StudentRow { student_id: string; name: string; register_number: string; total: number; paid: number; due: number }

const OFFICE = ['ADMIN', 'PRINCIPAL', 'STAFF', 'NON_TEACHING_STAFF'];
const rupees = (n: number) => '₹' + n.toLocaleString('en-IN', { maximumFractionDigits: 2 });
const fmtDate = (d: string | null) => (d ? new Date(d + 'T00:00:00').toLocaleDateString('en-GB', { day: '2-digit', month: 'short', year: 'numeric' }) : '-');
const input = 'w-full px-3 py-2 rounded-xl border border-[#ded9cf] bg-white text-sm focus:outline-none focus:border-[#a3161b]';

export const FeeModule: React.FC = () => {
  const { user } = useAuth();
  if (user && OFFICE.includes(user.role)) return <FeeOffice />;
  return <MyFee />;
};

// ---------- student ----------
const MyFee: React.FC = () => {
  const [s, setS] = useState<Summary | null>(null);
  const [err, setErr] = useState('');
  useEffect(() => { apiFetch<{ summary: Summary }>('/fee/me').then((r) => setS(r.summary)).catch((e) => setErr(e?.message || 'Could not load your fees.')); }, []);
  if (err) return <Card><Empty text={err} /></Card>;
  if (!s) return <p className="py-10 text-center text-sm text-slate-500">Loading…</p>;
  return <StudentFee s={s} />;
};

const StudentFee: React.FC<{ s: Summary; onPay?: (head?: HeadRow) => void }> = ({ s, onPay }) => (
  <div className="space-y-5">
    <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
      <StatCard label="Total fee" value={rupees(s.total)} tone="slate" />
      <StatCard label="Paid" value={rupees(s.paid)} tone="green" />
      <StatCard label="Due" value={rupees(s.due)} tone={s.due > 0 ? 'red' : 'green'} />
    </div>
    <Card title="Fee breakdown" right={onPay ? <button onClick={() => onPay()} className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-xl bg-[#a3161b] text-white text-xs font-semibold"><Plus className="w-3.5 h-3.5" />Record payment</button> : undefined}>
      {s.heads.length === 0 ? <Empty text="No fee has been set for this student's standard yet." /> : (
        <table className="w-full text-sm">
          <thead><tr className="text-left text-xs text-slate-500"><th className="py-2">Fee</th><th>Due date</th><th className="text-right">Amount</th><th className="text-right">Paid</th><th className="text-right">Due</th>{onPay && <th />}</tr></thead>
          <tbody>{s.heads.map((h) => (
            <tr key={h.id} className="border-t border-[#efe9df]">
              <td className="py-2 font-semibold text-slate-800">{h.name}{h.batch_name && <span className="text-xs text-slate-500 font-normal"> · {h.batch_name}</span>}{h.residents_only && <span className="text-xs text-slate-500 font-normal"> · hostel</span>}</td>
              <td className="text-slate-600">{fmtDate(h.due_date)}</td>
              <td className="text-right">{rupees(h.amount)}</td>
              <td className="text-right text-emerald-700">{rupees(h.paid)}</td>
              <td className="text-right">{h.due > 0 ? <Pill tone="red">{rupees(h.due)}</Pill> : <Pill tone="green">Paid</Pill>}</td>
              {onPay && <td className="text-right">{h.due > 0 && <button onClick={() => onPay(h)} className="text-xs font-semibold text-[#a3161b] hover:underline">Collect</button>}</td>}
            </tr>
          ))}</tbody>
        </table>
      )}
    </Card>
    <Card title="Receipts">
      {s.payments.length === 0 ? <Empty text="No payments recorded yet." /> : (
        <ul className="divide-y divide-[#efe9df]">{s.payments.map((p) => (
          <li key={p.id} className="py-2.5 flex items-center gap-3 text-sm">
            <Receipt className="w-4 h-4 text-[#a3161b] shrink-0" />
            <span className="flex-1 min-w-0"><b className="text-slate-800">{p.receipt_number}</b> <span className="text-slate-500">· {p.head_name} · {p.mode} · {fmtDate(p.paid_on)}{p.recorded_by_name ? ` · by ${p.recorded_by_name}` : ''}</span></span>
            <b className="text-slate-900">{rupees(p.amount)}</b>
          </li>
        ))}</ul>
      )}
    </Card>
  </div>
);

// ---------- office ----------
const FeeOffice: React.FC = () => {
  const [tab, setTab] = useState('Collect fee');
  const [opts, setOpts] = useState<Options | null>(null);
  const [err, setErr] = useState('');
  useEffect(() => { apiFetch<Options>('/fee/options').then(setOpts).catch((e) => setErr(e?.message || 'Could not load the fee options.')); }, []);
  if (err) return <Card><Empty text={err} /></Card>;
  if (!opts) return <p className="py-10 text-center text-sm text-slate-500">Loading…</p>;
  return (
    <div className="space-y-5">
      <TabBar items={['Collect fee', 'Fee setting']} value={tab} onChange={setTab} />
      {tab === 'Fee setting' ? <FeeSetting opts={opts} /> : <Collect opts={opts} />}
    </div>
  );
};

const blankHead = { standard: '11', batch_id: '', name: '', amount: '', due_date: '', residents_only: false };

const FeeSetting: React.FC<{ opts: Options }> = ({ opts }) => {
  const [heads, setHeads] = useState<Head[] | null>(null);
  const [std, setStd] = useState('All');
  const [form, setForm] = useState<typeof blankHead | null>(null);
  const [editId, setEditId] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const load = useCallback(() => apiFetch<{ heads: Head[] }>('/fee/heads').then((r) => setHeads(r.heads)).catch((e) => showToast(e?.message || 'Could not load fees.', 'error')), []);
  useEffect(() => { load(); }, [load]);
  const shown = (heads || []).filter((h) => std === 'All' || h.standard === std);
  const open = (h?: Head) => {
    setEditId(h?.id || null);
    setForm(h ? { standard: h.standard, batch_id: h.batch_id || '', name: h.name, amount: String(h.amount), due_date: h.due_date || '', residents_only: h.residents_only } : { ...blankHead, standard: std === 'All' ? '11' : std });
  };
  const save = async (e: React.FormEvent) => {
    e.preventDefault(); if (!form) return;
    setBusy(true);
    try {
      await apiFetch(editId ? `/fee/heads/${editId}` : '/fee/heads', { method: editId ? 'PUT' : 'POST', body: JSON.stringify({ ...form, batch_id: form.batch_id || null, due_date: form.due_date || null }) });
      showToast(editId ? 'Fee updated.' : 'Fee added.', 'success'); setForm(null); load();
    } catch (e: any) { showToast(e?.message || 'Could not save.', 'error'); } finally { setBusy(false); }
  };
  const remove = async (h: Head) => {
    try { await apiFetch(`/fee/heads/${h.id}`, { method: 'DELETE' }); showToast('Fee deleted.', 'success'); load(); } catch (e: any) { showToast(e?.message || 'Could not delete.', 'error'); }
  };
  const stdName = (id: string) => opts.standards.find((s) => s.id === id)?.name || id;
  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex flex-wrap gap-2">{['All', ...opts.standards.map((s) => s.id)].map((s) => <Chip key={s} active={std === s} onClick={() => setStd(s)}>{s === 'All' ? 'All' : stdName(s)}</Chip>)}</div>
        <button onClick={() => open()} className="inline-flex items-center gap-1.5 px-4 py-2 rounded-xl bg-[#a3161b] text-white text-xs font-semibold"><Plus className="w-3.5 h-3.5" />Add fee</button>
      </div>
      {form && (
        <Card title={editId ? 'Edit fee' : 'New fee'} right={<button onClick={() => setForm(null)} className="text-slate-500" aria-label="Close"><X className="w-4 h-4" /></button>}>
          <form onSubmit={save} className="grid sm:grid-cols-2 lg:grid-cols-3 gap-3 text-sm">
            <label className="space-y-1"><span className="text-xs font-semibold text-slate-600">Standard</span>
              <select className={input} value={form.standard} onChange={(e) => setForm({ ...form, standard: e.target.value })}>{opts.standards.map((s) => <option key={s.id} value={s.id}>{s.name}</option>)}</select></label>
            <label className="space-y-1"><span className="text-xs font-semibold text-slate-600">Batch</span>
              <select className={input} value={form.batch_id} onChange={(e) => setForm({ ...form, batch_id: e.target.value })}><option value="">Every batch</option>{opts.batches.map((b) => <option key={b.id} value={b.id}>{b.name}</option>)}</select></label>
            <label className="space-y-1"><span className="text-xs font-semibold text-slate-600">Fee name</span>
              <input className={input} value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} placeholder="Tuition fee" /></label>
            <label className="space-y-1"><span className="text-xs font-semibold text-slate-600">Amount (₹)</span>
              <input className={input} inputMode="decimal" value={form.amount} onChange={(e) => setForm({ ...form, amount: e.target.value.replace(/[^\d.]/g, '') })} /></label>
            <label className="space-y-1"><span className="text-xs font-semibold text-slate-600">Due date</span>
              <DateInput  className={input} value={form.due_date} onChange={(e) => setForm({ ...form, due_date: e.target.value })} /></label>
            <label className="flex items-center gap-2 pt-6"><input type="checkbox" checked={form.residents_only} onChange={(e) => setForm({ ...form, residents_only: e.target.checked })} /><span className="text-xs font-semibold text-slate-600">Hostel residents only</span></label>
            <div className="sm:col-span-2 lg:col-span-3 flex justify-end gap-2">
              <button type="button" onClick={() => setForm(null)} className="px-4 py-2 rounded-xl border border-[#ded9cf] text-xs font-semibold">Cancel</button>
              <button disabled={busy} className="px-4 py-2 rounded-xl bg-[#a3161b] text-white text-xs font-semibold disabled:opacity-50">{busy ? 'Saving…' : 'Save'}</button>
            </div>
          </form>
        </Card>
      )}
      <Card>
        {heads === null ? <p className="py-8 text-center text-sm text-slate-500">Loading…</p> : shown.length === 0 ? <Empty text="No fees set yet. Press Add fee to set the first one." /> : (
          <table className="w-full text-sm">
            <thead><tr className="text-left text-xs text-slate-500"><th className="py-2">Fee</th><th>Standard</th><th>Applies to</th><th>Due date</th><th className="text-right">Amount</th><th /></tr></thead>
            <tbody>{shown.map((h) => (
              <tr key={h.id} className="border-t border-[#efe9df]">
                <td className="py-2 font-semibold text-slate-800">{h.name}</td>
                <td>{stdName(h.standard)}</td>
                <td className="text-slate-600">{h.batch_name || 'Every batch'}{h.residents_only ? ' · hostel residents' : ''}</td>
                <td className="text-slate-600">{fmtDate(h.due_date)}</td>
                <td className="text-right font-semibold">{rupees(h.amount)}</td>
                <td className="text-right whitespace-nowrap">
                  <button onClick={() => open(h)} className="p-1.5 text-slate-500 hover:text-[#a3161b]" title="Edit"><Pencil className="w-3.5 h-3.5" /></button>
                  <button onClick={() => remove(h)} className="p-1.5 text-slate-500 hover:text-red-600" title="Delete"><Trash2 className="w-3.5 h-3.5" /></button>
                </td>
              </tr>
            ))}</tbody>
          </table>
        )}
      </Card>
    </div>
  );
};

const Collect: React.FC<{ opts: Options }> = ({ opts }) => {
  const [sectionId, setSectionId] = useState(opts.sections[0]?.id || '');
  const [rows, setRows] = useState<StudentRow[] | null>(null);
  const [search, setSearch] = useState('');
  const [openId, setOpenId] = useState<string | null>(null);
  const [summary, setSummary] = useState<Summary | null>(null);
  const [pay, setPay] = useState<{ head_id: string; amount: string; mode: string; paid_on: string } | null>(null);
  const [busy, setBusy] = useState(false);
  const loadRows = useCallback(() => {
    if (!sectionId) { setRows([]); return; }
    setRows(null);
    apiFetch<{ students: StudentRow[] }>(`/fee/students?section_id=${sectionId}`).then((r) => setRows(r.students)).catch((e) => { setRows([]); showToast(e?.message || 'Could not load students.', 'error'); });
  }, [sectionId]);
  useEffect(() => { loadRows(); setOpenId(null); }, [loadRows]);
  useEffect(() => {
    setSummary(null); setPay(null);
    if (openId) apiFetch<{ summary: Summary }>(`/fee/students/${openId}`).then((r) => setSummary(r.summary)).catch((e) => showToast(e?.message || 'Could not load the fee.', 'error'));
  }, [openId]);
  const shown = useMemo(() => (rows || []).filter((r) => !search || (r.name + ' ' + r.register_number).toLowerCase().includes(search.toLowerCase())), [rows, search]);
  const startPay = (h?: HeadRow) => setPay({ head_id: h?.id || '', amount: h ? String(h.due) : summary ? String(summary.due) : '', mode: opts.modes[0] || 'Cash', paid_on: new Date().toISOString().slice(0, 10) });
  const record = async (e: React.FormEvent) => {
    e.preventDefault(); if (!pay || !openId) return;
    setBusy(true);
    try {
      const r = await apiFetch<{ payment: Payment; summary: Summary }>('/fee/payments', { method: 'POST', body: JSON.stringify({ student_id: openId, head_id: pay.head_id || null, amount: pay.amount, mode: pay.mode, paid_on: pay.paid_on }) });
      showToast(`Receipt ${r.payment.receipt_number} saved.`, 'success'); setSummary(r.summary); setPay(null); loadRows();
    } catch (e: any) { showToast(e?.message || 'Could not record the payment.', 'error'); } finally { setBusy(false); }
  };
  const totals = (rows || []).reduce((a, r) => ({ total: a.total + r.total, paid: a.paid + r.paid, due: a.due + r.due }), { total: 0, paid: 0, due: 0 });
  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center gap-3">
        <select className={input + ' !w-auto'} value={sectionId} onChange={(e) => setSectionId(e.target.value)}>
          {opts.sections.length === 0 && <option value="">No sections yet</option>}
          {opts.sections.map((s) => <option key={s.id} value={s.id}>{s.name}</option>)}
        </select>
        <input className={input + ' !w-64'} placeholder="Search name or register number" value={search} onChange={(e) => setSearch(e.target.value)} />
      </div>
      <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
        <StatCard label="Section fee" value={rupees(totals.total)} tone="slate" />
        <StatCard label="Collected" value={rupees(totals.paid)} tone="green" />
        <StatCard label="Outstanding" value={rupees(totals.due)} tone={totals.due > 0 ? 'red' : 'green'} />
      </div>
      <div className="grid lg:grid-cols-[360px_1fr] gap-5 items-start">
        <Card title="Students" className="!p-3">
          {rows === null ? <p className="py-8 text-center text-sm text-slate-500">Loading…</p> : shown.length === 0 ? <Empty text="No students in this section." /> : (
            <ul className="space-y-1.5">{shown.map((r) => (
              <li key={r.student_id}>
                <button onClick={() => setOpenId(r.student_id)} className={`w-full text-left px-3 py-2 rounded-xl border text-sm flex items-center gap-2 ${openId === r.student_id ? 'border-[#a3161b] bg-[#fbf3f2]' : 'border-[#efe9df] hover:bg-[#faf7f2]'}`}>
                  <span className="flex-1 min-w-0"><b className="block truncate text-slate-800">{r.name}</b><span className="text-xs text-slate-500">{r.register_number}</span></span>
                  {r.total === 0 ? <Pill tone="grey">No fee</Pill> : r.due > 0 ? <Pill tone="red">{rupees(r.due)} due</Pill> : <Pill tone="green">Paid</Pill>}
                </button>
              </li>
            ))}</ul>
          )}
        </Card>
        <div className="space-y-4">
          {!openId ? <Card><Empty text="Pick a student to see their fee and record a payment." /></Card> : !summary ? <p className="py-10 text-center text-sm text-slate-500">Loading…</p> : (
            <>
              <Card><p className="text-base font-bold text-slate-900">{summary.name}</p><p className="text-xs text-slate-500">{summary.register_number} · {summary.section_name} · {summary.residence_status === 'RESIDENT' ? 'Hostel resident' : 'Day scholar'}</p></Card>
              {pay && (
                <Card title="Record payment" right={<button onClick={() => setPay(null)} className="text-slate-500" aria-label="Close"><X className="w-4 h-4" /></button>}>
                  <form onSubmit={record} className="grid sm:grid-cols-2 gap-3 text-sm">
                    <label className="space-y-1"><span className="text-xs font-semibold text-slate-600">For</span>
                      <select className={input} value={pay.head_id} onChange={(e) => { const h = summary.heads.find((x) => x.id === e.target.value); setPay({ ...pay, head_id: e.target.value, amount: h ? String(h.due) : pay.amount }); }}>
                        <option value="">General payment</option>{summary.heads.map((h) => <option key={h.id} value={h.id}>{h.name} ({rupees(h.due)} due)</option>)}
                      </select></label>
                    <label className="space-y-1"><span className="text-xs font-semibold text-slate-600">Amount (₹)</span>
                      <input className={input} inputMode="decimal" value={pay.amount} onChange={(e) => setPay({ ...pay, amount: e.target.value.replace(/[^\d.]/g, '') })} /></label>
                    <label className="space-y-1"><span className="text-xs font-semibold text-slate-600">Mode</span>
                      <select className={input} value={pay.mode} onChange={(e) => setPay({ ...pay, mode: e.target.value })}>{opts.modes.map((m) => <option key={m}>{m}</option>)}</select></label>
                    <label className="space-y-1"><span className="text-xs font-semibold text-slate-600">Paid on</span>
                      <DateInput  className={input} value={pay.paid_on} onChange={(e) => setPay({ ...pay, paid_on: e.target.value })} /></label>
                    <div className="sm:col-span-2 flex justify-end"><button disabled={busy} className="px-4 py-2 rounded-xl bg-[#a3161b] text-white text-xs font-semibold disabled:opacity-50">{busy ? 'Saving…' : 'Save receipt'}</button></div>
                  </form>
                </Card>
              )}
              <StudentFee s={summary} onPay={startPay} />
            </>
          )}
        </div>
      </div>
    </div>
  );
};
