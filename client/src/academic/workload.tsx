import React, { useMemo, useState } from 'react';
import { baseCalendar } from './calendarData';
import { Chip, Card } from './ui';
import { SLOTS, getStaff, getTimetables } from './sampleData';

// One scheduled period in a normal week. dow: 0 = Monday ... 5 = Saturday.
export interface Period { dept: string; dow: number; minutes: number; teacher?: string }

const MONTHS = ['January', 'February', 'March', 'April', 'May', 'June', 'July', 'August', 'September', 'October', 'November', 'December'];
const iso = (d: Date) => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`;

const holidaySet = (): Set<string> => {
  const out = new Set<string>();
  baseCalendar().filter((e) => e.event_type === 'HOLIDAY').forEach((e) => {
    const end = new Date(`${e.end_date || e.event_date}T00:00:00`);
    for (let d = new Date(`${e.event_date}T00:00:00`); d <= end; d.setDate(d.getDate() + 1)) out.add(iso(d));
  });
  return out;
};

// How many times each weekday (Mon..Sat) is a teaching day between two dates, leaving out Sundays and listed holidays.
export const teachingDays = (from: Date, to: Date): number[] => {
  const counts = [0, 0, 0, 0, 0, 0]; const off = holidaySet();
  for (let d = new Date(from); d <= to; d.setDate(d.getDate() + 1)) {
    const dow = (d.getDay() + 6) % 7;
    if (dow < 6 && !off.has(iso(d))) counts[dow]++;
  }
  return counts;
};

// The academic year runs June to March.
export const academicYear = (ref = new Date()) => {
  const y = ref.getMonth() >= 5 ? ref.getFullYear() : ref.getFullYear() - 1;
  return { from: new Date(y, 5, 1), to: new Date(y + 1, 2, 31), label: `${y}-${String(y + 1).slice(2)}` };
};

export interface Row { dept: string; periods: number; hours: number; teachers: number }
export const rollup = (periods: Period[], days: number[]): Row[] => {
  const map = new Map<string, { periods: number; minutes: number; who: Set<string> }>();
  periods.forEach((p) => {
    const m = map.get(p.dept) ?? { periods: 0, minutes: 0, who: new Set<string>() };
    m.periods += days[p.dow]; m.minutes += days[p.dow] * p.minutes; if (p.teacher) m.who.add(p.teacher);
    map.set(p.dept, m);
  });
  return [...map.entries()].map(([dept, m]) => ({ dept, periods: m.periods, hours: Math.round((m.minutes / 60) * 10) / 10, teachers: m.who.size })).sort((a, b) => b.periods - a.periods);
};

export const toMinutes = (a: string, b: string): number => {
  const t = (s: string) => { const m = s.match(/(\d{1,2}):(\d{2})\s*(AM|PM)?/i); if (!m) return NaN; let h = +m[1] % 12; if ((m[3] || '').toUpperCase() === 'PM' || (!m[3] && +m[1] === 12)) h += 12; if (!m[3] && +m[1] !== 12) h = +m[1]; return h * 60 + +m[2]; };
  const d = t(b) - t(a); return d > 0 && d < 240 ? d : 50;
};

export const DeptWorkload: React.FC<{ periods: Period[]; title?: string; subject?: string }> = ({ periods, title = 'Department workload', subject = 'Department' }) => {
  const now = new Date();
  const [view, setView] = useState<'Week' | 'Month' | 'Year'>('Week');
  const [month, setMonth] = useState(now.getMonth());
  const ay = useMemo(() => academicYear(now), []); // eslint-disable-line react-hooks/exhaustive-deps

  const { days, label } = useMemo(() => {
    if (view === 'Week') return { days: [1, 1, 1, 1, 1, 1], label: 'in a normal week' };
    if (view === 'Month') {
      const y = month >= 5 ? ay.from.getFullYear() : ay.to.getFullYear();
      return { days: teachingDays(new Date(y, month, 1), new Date(y, month + 1, 0)), label: `in ${MONTHS[month]} ${y}, leaving out Sundays and holidays` };
    }
    return { days: teachingDays(ay.from, ay.to), label: `in the ${ay.label} academic year, leaving out Sundays and holidays` };
  }, [view, month, ay]);

  const rows = useMemo(() => rollup(periods, days), [periods, days]);
  const max = Math.max(1, ...rows.map((r) => r.periods));
  const totalP = rows.reduce((a, r) => a + r.periods, 0); const totalH = Math.round(rows.reduce((a, r) => a + r.hours, 0) * 10) / 10;
  const monthOrder = [5, 6, 7, 8, 9, 10, 11, 0, 1, 2];

  return (
    <Card title={title} right={
      <div className="flex flex-wrap items-center gap-1.5 justify-end">
        {(['Week', 'Month', 'Year'] as const).map((v) => <Chip key={v} active={view === v} onClick={() => setView(v)}>{v}</Chip>)}
        {view === 'Month' && <select value={month} onChange={(e) => setMonth(+e.target.value)} aria-label="Month" className="px-2 py-1.5 rounded-xl border border-[#ded9cf] bg-white text-xs">{monthOrder.map((m) => <option key={m} value={m}>{MONTHS[m]}</option>)}</select>}
      </div>}>
      {rows.length === 0 ? <p className="py-6 text-sm text-slate-500 text-center">No periods are scheduled yet, so there is no workload to show.</p> : (
        <>
          <p className="text-xs text-slate-500 mb-3"><b className="text-slate-900">{totalP}</b> periods and <b className="text-slate-900">{totalH}</b> teaching hours {label}.</p>
          <div className="overflow-x-auto">
            <table className="w-full min-w-[560px] text-xs">
              <thead><tr className="text-left text-slate-500 border-b border-[#f0ebe4]"><th className="py-2 pr-3">{subject}</th><th className="pr-3 text-right">Periods</th><th className="pr-3 text-right">Hours</th>{rows.some((r) => r.teachers) && <th className="pr-3 text-right">Teachers</th>}{rows.some((r) => r.teachers) && <th className="pr-3 text-right">Periods per teacher</th>}<th className="w-40">Share</th></tr></thead>
              <tbody>
                {rows.map((r) => (
                  <tr key={r.dept} className="border-b border-[#f7f2ec]">
                    <td className="py-2 pr-3 font-semibold text-slate-900">{r.dept}</td>
                    <td className="pr-3 text-right tabular-nums">{r.periods}</td>
                    <td className="pr-3 text-right tabular-nums">{r.hours}</td>
                    {rows.some((x) => x.teachers) && <td className="pr-3 text-right tabular-nums">{r.teachers || '-'}</td>}
                    {rows.some((x) => x.teachers) && <td className="pr-3 text-right tabular-nums">{r.teachers ? Math.round((r.periods / r.teachers) * 10) / 10 : '-'}</td>}
                    <td><div className="h-2 rounded-full bg-[#f3ede6] overflow-hidden"><div className="h-full rounded-full bg-[#a3161b]" style={{ width: `${(r.periods / max) * 100}%` }} /></div></td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </>
      )}
    </Card>
  );
};

// ---- adapters ----
const classMinutes = SLOTS.filter((s) => s.kind === 'class').map((s) => toMinutes(s.start, s.end));

export const sectionPeriods = (sectionId: string): Period[] => {
  const grid = getTimetables().get(sectionId); const staff = getStaff(); if (!grid) return [];
  return grid.flatMap((row, dow) => row.map((c, p) => ({ dept: c.subject as string, dow, minutes: classMinutes[p] ?? 50, teacher: staff.find((s) => s.id === c.staffId)?.name })));
};
export const collegePeriods = (): Period[] => [...getTimetables().keys()].flatMap(sectionPeriods);
export const teacherPeriods = (staffId: string): Period[] => {
  const staff = getStaff().find((s) => s.id === staffId);
  return [...getTimetables().values()].flatMap((grid) => grid.flatMap((row, dow) => row.flatMap((c, p) => (c.staffId === staffId ? [{ dept: staff?.subject ?? c.subject, dow, minutes: classMinutes[p] ?? 50, teacher: staff?.name }] : []))));
};

interface ApiEntry { day_of_week: string; start_time: string; end_time: string; subject_name: string; teacher_name?: string }
const DAYS = ['Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday'];
export const apiPeriods = (entries: ApiEntry[]): Period[] => entries.flatMap((e) => {
  const dow = DAYS.indexOf(e.day_of_week); if (dow < 0) return [];
  return [{ dept: e.subject_name, dow, minutes: toMinutes(e.start_time, e.end_time), teacher: e.teacher_name }];
});
