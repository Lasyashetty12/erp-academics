import React, { useEffect, useState } from 'react';
import { RefreshCw } from 'lucide-react';
import { apiFetch } from '../services/api';
import { Card } from '../academic/ui';

type Entry = { id: number; subject_name: string; teacher_name: string; room_name: string; day_of_week: string; period_number: number };
type Period = { number: number; start: string; end: string };
const DAYS = ['Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday'];

// The student's own class timetable, as the college published it.
export const StudentTimetableView: React.FC = () => {
  const [entries, setEntries] = useState<Entry[] | null>(null);
  const [periods, setPeriods] = useState<Period[]>([]);
  const [error, setError] = useState('');
  const load = () => {
    setError(''); setEntries(null);
    Promise.all([
      apiFetch<Entry[] | { results: Entry[] }>('/timetable/'),
      apiFetch<Period[]>('/timetable/periods').catch(() => [] as Period[]),
    ]).then(([e, p]) => { setEntries(Array.isArray(e) ? e : e.results); setPeriods(p); })
      .catch((e) => setError(e?.message || 'Could not load your timetable.'));
  };
  useEffect(load, []);

  if (error) return (
    <div className="py-16 text-center space-y-3">
      <p className="text-sm text-red-700 font-semibold">{error}</p>
      <button onClick={load} className="inline-flex items-center gap-2 px-4 py-2 rounded-xl bg-[#a3161b] text-white text-xs font-bold"><RefreshCw className="w-3.5 h-3.5" /> Try again</button>
    </div>
  );
  if (!entries) return <p className="py-16 text-center text-sm text-slate-500">Loading…</p>;
  if (!entries.length) return <div className="rounded-3xl border border-[#ded9cf] bg-[#fdfcfb] p-10 text-center text-sm text-slate-500">Your timetable hasn't been published yet.</div>;

  const numbers = [...new Set([...periods.map((p) => p.number), ...entries.map((e) => e.period_number)])].sort((a, b) => a - b);
  const days = DAYS.filter((d) => entries.some((e) => e.day_of_week === d) || d !== 'Saturday');
  const at = (day: string, n: number) => entries.find((e) => e.day_of_week === day && e.period_number === n);
  const time = (n: number) => { const p = periods.find((x) => x.number === n); return p ? `${p.start} – ${p.end}` : ''; };
  const today = new Date().toLocaleDateString('en-US', { weekday: 'long' });

  return (
    <Card title="My class timetable">
      <div className="overflow-x-auto">
        <table className="w-full min-w-[640px] border-separate border-spacing-1 text-xs">
          <thead>
            <tr><th className="w-24 text-left text-slate-500 font-semibold p-2">Period</th>{days.map((d) => <th key={d} className={`p-2 text-left font-bold rounded-lg ${d === today ? 'bg-[#a3161b] text-white' : 'bg-[#faf6ee] text-slate-700'}`}>{d}</th>)}</tr>
          </thead>
          <tbody>
            {numbers.map((n) => (
              <tr key={n}>
                <td className="p-2 align-top"><b className="text-slate-800">Period {n}</b><span className="block text-[11px] text-slate-500">{time(n)}</span></td>
                {days.map((d) => {
                  const e = at(d, n);
                  return (
                    <td key={d} className={`p-2 align-top rounded-lg border ${e ? 'border-[#ece4da] bg-white' : 'border-transparent bg-[#faf9f6]'} ${d === today ? 'ring-1 ring-[#a3161b]/30' : ''}`}>
                      {e ? <><b className="block text-slate-900">{e.subject_name}</b><span className="block text-slate-600">{e.teacher_name}</span><span className="block text-[11px] text-slate-500">Room {e.room_name}</span></> : <span className="text-slate-300">–</span>}
                    </td>
                  );
                })}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </Card>
  );
};
