// The head of department's timetable: every faculty member of the department, not only their own periods.
// Day view: one row per faculty, one column per period. Week view: one faculty member's whole week.
// Accepted leave shows who covers; periods covered for someone else show as extra.
import React, { useState } from 'react';
import { SLOTS, WEEKDAYS, getTimetables, sectionById, staffWeekLoad, type Staff } from './sampleData';
import { LeavePanel, WeekPicker, useWeekSubs, weekAt } from './leave';
import { useAuth } from '../context/AuthContext';
import { Avatar, Card, Chip, PageHead } from './ui';
import { MySlots, MyWeek } from './TimetableAcademic';

const classSlots = SLOTS.filter((s) => s.kind === 'class');

export const DeptTimetable: React.FC<{ name: string; faculty: Staff[]; staffId?: string; onExit: () => void }> = ({ name: dept, faculty: all, staffId, onExit }) => {
  const { user } = useAuth();
  const faculty = [...all].sort((a, b) => (a.role === 'HOD' ? -1 : 0) - (b.role === 'HOD' ? -1 : 0) || a.name.localeCompare(b.name));
  const [mode, setMode] = useState<'day' | 'faculty' | 'mine'>('day');
  const today = new Date().getDay();
  const [day, setDay] = useState(today >= 1 && today <= 6 ? today - 1 : 0);
  const [offset, setOffset] = useState(0);
  const [who, setWho] = useState(faculty[0]?.id || '');
  const [tick, setTick] = useState(0);
  const w = useWeekSubs(tick, offset); const wk = weekAt(offset);
  const tt = getTimetables();

  const cell = (fid: string, di: number, pi: number) => {
    const own = staffWeekLoad(fid)[di][pi];
    if (own) {
      const away = w.coveredFor(fid, di, pi + 1);
      const sec = sectionById(own.sectionId); const subject = tt.get(own.sectionId)?.[di]?.[pi]?.subject;
      if (away) return <div className="rounded-lg border border-dashed border-slate-300 bg-slate-50 px-2 py-1 opacity-80"><b className="block text-slate-500 line-through truncate">{sec?.title}</b><span className="text-[10px] text-slate-600">On leave · {away.substitute_name} covers</span></div>;
      return <div className="rounded-lg border border-[#e7d3b0] bg-[#fff7e6] px-2 py-1"><b className="block text-slate-900 truncate">{sec?.title}</b><span className="text-[10px] text-slate-500">{subject}</span></div>;
    }
    const extra = w.covering(fid, di, pi + 1);
    if (extra) return <div className="rounded-lg border border-emerald-300 bg-emerald-50 px-2 py-1"><b className="block text-slate-900 truncate">{extra.class_name}</b><span className="text-[10px] text-emerald-800">Substitute for {extra.teacher_name}</span></div>;
    return <div className="rounded-lg bg-[#f6f3ee] px-2 py-1.5 text-[10px] text-slate-400 text-center">Free</div>;
  };
  const periodsOf = (fid: string) => {
    const g = staffWeekLoad(fid); let n = 0;
    g.forEach((r, di) => r.forEach((c, pi) => { if (c ? !w.coveredFor(fid, di, pi + 1) : !!w.covering(fid, di, pi + 1)) n++; }));
    return n;
  };

  return (
    <div className="space-y-5 max-w-7xl mx-auto">
      <PageHead title="Department timetable" sub={`${dept} · ${faculty.length} faculty`} onBack={onExit} />
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex gap-1.5">
          <Chip active={mode === 'day'} onClick={() => setMode('day')}>All faculty · day</Chip>
          <Chip active={mode === 'faculty'} onClick={() => setMode('faculty')}>Faculty · week</Chip>
          <Chip active={mode === 'mine'} onClick={() => setMode('mine')}>My timetable</Chip>
        </div>
        {mode === 'day' && <WeekPicker offset={offset} onChange={setOffset} />}
      </div>

      {mode === 'day' && (
        <Card title={`${WEEKDAYS[day]} ${wk[day].getDate()} ${wk[day].toLocaleDateString('en-GB', { month: 'short' })} · faculty by period`} right={<div className="flex gap-1.5 flex-wrap justify-end">{WEEKDAYS.map((n, i) => <Chip key={n} active={day === i} onClick={() => setDay(i)}>{n}</Chip>)}</div>}>
          {faculty.length === 0 ? <p className="text-sm text-slate-500 py-6 text-center">No faculty in this department yet.</p> : (
            <div className="overflow-x-auto">
              <table className="w-full min-w-[900px] text-xs border-separate border-spacing-y-1">
                <thead><tr className="text-left text-slate-500"><th className="py-2 pr-3 w-52">Faculty</th>{classSlots.map((s, i) => <th key={s.key} className="pr-2">P{i + 1}<span className="block font-normal text-[10px]">{s.start}</span></th>)}</tr></thead>
                <tbody>
                  {faculty.map((f) => (
                    <tr key={f.id}>
                      <td className="pr-3 py-1 align-top"><button onClick={() => { setWho(f.id); setMode('faculty'); }} className="flex items-center gap-2 text-left hover:text-[#a3161b]"><Avatar name={f.name} pid={f.id} size={30} /><span><b className="block text-slate-900 text-[12px]">{f.name}</b><span className="text-[10px] text-slate-500">{periodsOf(f.id)} periods this week</span></span></button></td>
                      {classSlots.map((_, pi) => <td key={pi} className="pr-2 align-top">{cell(f.id, day, pi)}</td>)}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </Card>
      )}

      {mode === 'faculty' && (
        <>
          <div className="flex flex-wrap gap-1.5">{faculty.map((f) => <Chip key={f.id} active={who === f.id} onClick={() => setWho(f.id)}>{f.name}</Chip>)}</div>
          {who && <MySlots key={`${who}-${offset}`} staffId={who} tick={tick} readOnly title={`${faculty.find((f) => f.id === who)?.name || 'Faculty'} · periods this week`} />}
        </>
      )}

      {mode === 'mine' && <MyWeek staffId={staffId} />}
      {mode !== 'mine' && <LeavePanel key={tick} role={user?.role || 'HOD'} onChanged={() => setTick((t) => t + 1)} />}
    </div>
  );
};
