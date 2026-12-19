// Leave for one period: the teacher asks, the head of department accepts it with a substitute or rejects it.
// An accepted request is a dated change, shown in this week's class and teacher timetables.
import React, { useCallback, useEffect, useState } from 'react';
import { apiFetch } from '../services/api';
import { showToast } from '../utils/toast';
import { Card, Pill } from './ui';
import { Empty } from './uiPeople';

export interface LeaveRow {
  id: number; status: 'PENDING' | 'APPROVED' | 'REJECTED'; date: string; day: number; period: number; class_id: string; class_name: string; subject: string;
  reason: string; note: string; teacher_id: string; teacher_name: string; department: string; substitute_id: string | null; substitute_name: string; decided_by: string;
}

const iso = (d: Date) => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`;
/** Monday to Saturday of the week that holds `base`. */
export const weekDates = (base = new Date()): Date[] => {
  const mon = new Date(base); mon.setHours(12, 0, 0, 0); mon.setDate(mon.getDate() - ((mon.getDay() + 6) % 7));
  return Array.from({ length: 6 }, (_, i) => { const d = new Date(mon); d.setDate(mon.getDate() + i); return d; });
};
export const dayLabel = (iso_: string) => new Date(iso_ + 'T12:00:00').toLocaleDateString('en-GB', { weekday: 'short', day: '2-digit', month: 'short' });

/** The approved substitutions of this week (class, day, period -> who covers). Reloads when `tick` changes. */
/** How many weeks the date is from this week (negative for earlier ones). */
export const offsetOf = (isoDate: string) => {
  const mon = (d: Date) => { const x = new Date(d); x.setHours(12, 0, 0, 0); x.setDate(x.getDate() - ((x.getDay() + 6) % 7)); return x; };
  return Math.round((mon(new Date(isoDate + 'T12:00:00')).getTime() - mon(new Date()).getTime()) / (7 * 864e5));
};
export const weekAt = (offset: number) => weekDates(new Date(Date.now() + offset * 7 * 864e5));

/** Arrows to look at last week, this week or later weeks, where an accepted leave shows on its own date. */
export const WeekPicker: React.FC<{ offset: number; onChange: (n: number) => void }> = ({ offset, onChange }) => {
  const w = weekAt(offset); const fmt = (d: Date) => d.toLocaleDateString('en-GB', { day: '2-digit', month: 'short' });
  return (
    <span className="inline-flex items-center gap-1.5 text-xs">
      <button onClick={() => onChange(offset - 1)} className="px-2 py-1 rounded-lg border border-[#ded9cf] bg-white font-bold" aria-label="Earlier week">‹</button>
      <b className="text-slate-800 min-w-[130px] text-center">{offset === 0 ? 'This week' : offset === 1 ? 'Next week' : offset === -1 ? 'Last week' : 'Week'} · {fmt(w[0])} – {fmt(w[5])}</b>
      <button onClick={() => onChange(offset + 1)} className="px-2 py-1 rounded-lg border border-[#ded9cf] bg-white font-bold" aria-label="Later week">›</button>
      <label className="relative inline-flex items-center gap-1 px-2 py-1 rounded-lg border border-[#ded9cf] bg-white cursor-pointer hover:border-[#c28535]" title="Pick a date from the calendar">
        <svg viewBox="0 0 24 24" className="w-4 h-4 text-slate-600" fill="none" stroke="currentColor" strokeWidth="2"><rect x="3" y="5" width="18" height="16" rx="2" /><path d="M3 10h18M8 3v4M16 3v4" /></svg>
        <input type="date" aria-label="Go to the week of a date" onChange={(e) => e.target.value && onChange(offsetOf(e.target.value))} className="absolute inset-0 opacity-0 cursor-pointer w-full" />
      </label>
    </span>
  );
};

export function useWeekSubs(tick = 0, offset = 0) {
  const [subs, setSubs] = useState<LeaveRow[]>([]);
  useEffect(() => {
    let live = true;
    const w = weekAt(offset);
    apiFetch<{ substitutions: LeaveRow[] }>(`/timetable/substitutions?from=${iso(w[0])}&to=${iso(w[5])}`)
      .then((r) => live && setSubs(r.substitutions || []))
      .catch(() => live && setSubs([]));
    return () => { live = false; };
  }, [tick, offset]);
  return {
    subs,
    /** The substitution for this class at this day (0 = Monday) and period, if any. */
    forClass: (classId: string, day: number, period: number) => subs.find((s) => s.class_id === classId && s.day === day && s.period === period),
    /** The substitution that takes this teacher's own period away. */
    coveredFor: (teacherId: string, day: number, period: number) => subs.find((s) => s.teacher_id === teacherId && s.day === day && s.period === period),
    /** The substitutions this teacher teaches in place of someone else. */
    covering: (teacherId: string, day: number, period: number) => subs.find((s) => s.substitute_id === teacherId && s.day === day && s.period === period),
  };
}

const tone = (s: LeaveRow['status']) => (s === 'APPROVED' ? 'green' : s === 'REJECTED' ? 'red' : 'gold');
const label = (s: LeaveRow['status']) => (s === 'APPROVED' ? 'Accepted' : s === 'REJECTED' ? 'Rejected' : 'Waiting');

/** The slot picked on the teacher's timetable: choose the date and give a reason. */
export const LeaveDialog: React.FC<{ entryId: number; day: number; period: number; title: string; onClose: () => void; onSent: () => void }> = ({ entryId, day, period, title, onClose, onSent }) => {
  const dates = [...weekDates(), ...weekDates(new Date(Date.now() + 7 * 864e5)), ...weekDates(new Date(Date.now() + 14 * 864e5))]
    .filter((d, i) => i % 6 === day).filter((d) => iso(d) >= iso(new Date()));
  const [date, setDate] = useState(dates[0] ? iso(dates[0]) : '');
  const [reason, setReason] = useState('');
  const [busy, setBusy] = useState(false);
  const send = async () => {
    setBusy(true);
    try {
      await apiFetch('/timetable/leave-requests', { method: 'POST', body: JSON.stringify({ entry_id: entryId, date, reason }) });
      showToast('Leave request sent to your head of department.', 'success');
      onSent(); onClose();
    } catch (e: any) { showToast(e?.message || 'Could not send the request.', 'error'); } finally { setBusy(false); }
  };
  return (
    <div className="fixed inset-0 z-[80] bg-black/40 flex items-center justify-center p-4" onClick={onClose}>
      <div className="bg-white rounded-3xl p-5 w-full max-w-md space-y-4" onClick={(e) => e.stopPropagation()}>
        <div><h3 className="text-base font-bold font-heading text-slate-900">Request leave for this period</h3><p className="text-xs text-slate-500 mt-0.5">{title} · Period {period}</p></div>
        <label className="block text-xs font-semibold text-slate-600">Date
          <select value={date} onChange={(e) => setDate(e.target.value)} className="mt-1 w-full rounded-xl border border-[#ded9cf] px-3 py-2 text-sm">
            {dates.map((d) => <option key={iso(d)} value={iso(d)}>{dayLabel(iso(d))}</option>)}
          </select>
        </label>
        <label className="block text-xs font-semibold text-slate-600">Reason
          <textarea value={reason} onChange={(e) => setReason(e.target.value)} rows={3} maxLength={300} placeholder="Why are you away?" className="mt-1 w-full rounded-xl border border-[#ded9cf] px-3 py-2 text-sm" />
        </label>
        <div className="flex justify-end gap-2">
          <button onClick={onClose} className="px-4 py-2 rounded-xl border border-[#ded9cf] text-sm font-semibold text-slate-700">Cancel</button>
          <button disabled={busy || !date} onClick={send} className="px-4 py-2 rounded-xl bg-[#a3161b] text-white text-sm font-bold disabled:opacity-50">{busy ? 'Sending…' : 'Send to HOD'}</button>
        </div>
      </div>
    </div>
  );
};

/** Choose the substitute for one request, or reject it. */
const DecideDialog: React.FC<{ row: LeaveRow; onClose: () => void; onDone: () => void }> = ({ row, onClose, onDone }) => {
  const [teachers, setTeachers] = useState<{ id: string; name: string; department: string; same_department: boolean; periods_a_week: number }[] | null>(null);
  const [pick, setPick] = useState('');
  const [note, setNote] = useState('');
  const [busy, setBusy] = useState(false);
  useEffect(() => {
    apiFetch<{ teachers: NonNullable<typeof teachers> }>(`/timetable/leave-requests/${row.id}/available`).then((r) => setTeachers(r.teachers)).catch((e: any) => { showToast(e?.message || 'Could not load teachers.', 'error'); setTeachers([]); });
  }, [row.id]);
  const decide = async (action: 'approve' | 'reject') => {
    setBusy(true);
    try {
      await apiFetch(`/timetable/leave-requests/${row.id}/decide`, { method: 'POST', body: JSON.stringify({ action, substitute_id: pick, note }) });
      showToast(action === 'approve' ? 'Leave accepted. The timetable now shows the substitute.' : 'Leave rejected.', 'success');
      onDone(); onClose();
    } catch (e: any) { showToast(e?.message || 'Could not save.', 'error'); } finally { setBusy(false); }
  };
  return (
    <div className="fixed inset-0 z-[80] bg-black/40 flex items-center justify-center p-4" onClick={onClose}>
      <div className="bg-white rounded-3xl p-5 w-full max-w-lg max-h-[90vh] overflow-y-auto space-y-4" onClick={(e) => e.stopPropagation()}>
        <div>
          <h3 className="text-base font-bold font-heading text-slate-900">{row.teacher_name} · leave request</h3>
          <p className="text-xs text-slate-500 mt-0.5">{dayLabel(row.date)} · Period {row.period} · {row.class_name} · {row.subject}</p>
          {row.reason && <p className="text-sm text-slate-700 mt-2 rounded-xl bg-[#faf6ee] px-3 py-2">“{row.reason}”</p>}
        </div>
        <div>
          <p className="text-xs font-bold text-slate-600 mb-1.5">Substitute (free in this period)</p>
          {teachers === null ? <p className="text-sm text-slate-500">Loading…</p> : teachers.length === 0 ? <p className="text-sm text-red-700">No teacher is free in this period.</p> : (
            <div className="max-h-56 overflow-y-auto space-y-1.5">
              {teachers.map((t) => (
                <button key={t.id} onClick={() => setPick(t.id)} className={`w-full text-left rounded-xl border px-3 py-2 text-sm flex items-center justify-between gap-2 ${pick === t.id ? 'border-[#a3161b] bg-[#fff6f4]' : 'border-[#ece4da] hover:border-[#c28535]'}`}>
                  <span><b className="text-slate-900">{t.name}</b><span className="block text-[11px] text-slate-500">{t.department || 'No department'} · {t.periods_a_week} periods a week</span></span>
                  {t.same_department && <Pill tone="green">Same department</Pill>}
                </button>
              ))}
            </div>
          )}
        </div>
        <input value={note} onChange={(e) => setNote(e.target.value)} maxLength={300} placeholder="Note to the teacher (optional)" className="w-full rounded-xl border border-[#ded9cf] px-3 py-2 text-sm" />
        <div className="flex justify-between gap-2">
          <button disabled={busy} onClick={() => decide('reject')} className="px-4 py-2 rounded-xl border border-red-300 text-red-700 text-sm font-semibold disabled:opacity-50">Reject</button>
          <div className="flex gap-2">
            <button onClick={onClose} className="px-4 py-2 rounded-xl border border-[#ded9cf] text-sm font-semibold text-slate-700">Close</button>
            <button disabled={busy || !pick} onClick={() => decide('approve')} className="px-4 py-2 rounded-xl bg-[#a3161b] text-white text-sm font-bold disabled:opacity-50">Accept with substitute</button>
          </div>
        </div>
      </div>
    </div>
  );
};

/** Requests of this teacher (mine) and, for a head of department or the principal, the ones waiting for a decision (review). */
export const LeavePanel: React.FC<{ role: string; onChanged?: () => void }> = ({ role, onChanged }) => {
  const [data, setData] = useState<{ mine: LeaveRow[]; review: LeaveRow[] } | null>(null);
  const [deciding, setDeciding] = useState<LeaveRow | null>(null);
  const load = useCallback(() => { apiFetch<{ mine: LeaveRow[]; review: LeaveRow[] }>('/timetable/leave-requests').then(setData).catch(() => setData({ mine: [], review: [] })); }, []);
  useEffect(load, [load]);
  const changed = () => { load(); onChanged?.(); };
  if (!data) return null;
  const canReview = ['HOD', 'ADMIN', 'PRINCIPAL'].includes(role);
  const withdraw = async (id: number) => { try { await apiFetch(`/timetable/leave-requests/${id}`, { method: 'DELETE' }); changed(); } catch (e: any) { showToast(e?.message || 'Could not withdraw.', 'error'); } };
  const line = (r: LeaveRow, review: boolean) => (
    <li key={r.id} className="py-2.5 flex flex-wrap items-center gap-3 text-sm">
      <span className="min-w-0 flex-1">
        <b className="text-slate-900">{review ? `${r.teacher_name} · ` : ''}{dayLabel(r.date)} · Period {r.period}</b>
        <span className="block text-xs text-slate-500">{r.class_name} · {r.subject}{r.reason ? ` · “${r.reason}”` : ''}</span>
        {r.status === 'APPROVED' && <span className="block text-xs text-emerald-700">Substitute: <b>{r.substitute_name}</b>{r.note ? ` · ${r.note}` : ''}</span>}
        {r.status === 'REJECTED' && r.note && <span className="block text-xs text-red-700">{r.note}</span>}
      </span>
      <Pill tone={tone(r.status)}>{label(r.status)}</Pill>
      {review && r.status === 'PENDING' && <button onClick={() => setDeciding(r)} className="px-3 py-1.5 rounded-xl bg-[#a3161b] text-white text-xs font-bold">Review</button>}
      {!review && r.status === 'PENDING' && <button onClick={() => withdraw(r.id)} className="px-3 py-1.5 rounded-xl border border-[#ded9cf] text-xs font-semibold text-slate-700">Withdraw</button>}
    </li>
  );
  const waiting = data.review.filter((r) => r.status === 'PENDING').length;
  return (
    <>
      {canReview && (
        <Card title="Leave requests to decide" right={<Pill tone={waiting ? 'gold' : 'grey'}>{waiting} waiting</Pill>}>
          {data.review.length === 0 ? <Empty text="No leave requests from your department." /> : <ul className="divide-y divide-[#f3ede6]">{data.review.map((r) => line(r, true))}</ul>}
        </Card>
      )}
      {role !== 'ADMIN' && role !== 'PRINCIPAL' && (
        <Card title="My leave requests" right={<span className="text-xs text-slate-500">Tap one of your periods in the table above to ask for leave</span>}>
          {data.mine.length === 0 ? <Empty text="You have not asked for leave." /> : <ul className="divide-y divide-[#f3ede6]">{data.mine.map((r) => line(r, false))}</ul>}
        </Card>
      )}
      {deciding && <DecideDialog row={deciding} onClose={() => setDeciding(null)} onDone={changed} />}
    </>
  );
};
