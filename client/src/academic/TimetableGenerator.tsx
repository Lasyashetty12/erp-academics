import React, { useMemo, useState } from 'react';
import { allSections, getStandards } from './sampleData';
import { Card, Chip, PageHead } from './ui';
import { usePS } from './persist';
import { loadClassrooms } from './classrooms';

export interface GenSettings {
  days: string[]; start: string; end: string; periodMin: number;
  lunchStart: string; lunchMin: number; washroomMin: number; sectionIds: string[]; satPeriodMin?: number;
}
export interface GenSlot { key: string; label: string; start: string; end: string; kind: 'class' | 'washroom' | 'lunch' }
const DAYS = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat'];
const KEY = 'mt-tt-blank';

const toMin = (t: string) => { const [h, m] = t.split(':').map(Number); return (h || 0) * 60 + (m || 0); };
const fmt = (m: number) => { const h = Math.floor(m / 60) % 24; const mm = m % 60; return `${String(h % 12 || 12).padStart(2, '0')}:${String(mm).padStart(2, '0')} ${h >= 12 ? 'PM' : 'AM'}`; };

// Periods fill the day. The washroom break sits half-way between the start and the lunch break
// (on the nearest period boundary), then the lunch break, then the remaining periods.
export const buildSlots = (s: GenSettings): GenSlot[] => {
  const start = toMin(s.start), end = toMin(s.end), lunchAt = toMin(s.lunchStart);
  const washAt = start + Math.round((lunchAt - start) / 2);
  const out: GenSlot[] = []; let cur = start; let p = 0; let wash = s.washroomMin <= 0; let lunch = s.lunchMin <= 0;
  while (cur < end) {
    if (!wash && cur >= washAt - s.periodMin / 2) { out.push({ key: 'W', label: 'Washroom break', start: fmt(cur), end: fmt(cur + s.washroomMin), kind: 'washroom' }); cur += s.washroomMin; wash = true; continue; }
    if (!lunch && cur >= lunchAt - s.periodMin / 2) { out.push({ key: 'L', label: 'Lunch break', start: fmt(cur), end: fmt(cur + s.lunchMin), kind: 'lunch' }); cur += s.lunchMin; lunch = true; continue; }
    if (cur + s.periodMin > end) break;
    p++; out.push({ key: 'P' + p, label: `Period ${p}`, start: fmt(cur), end: fmt(cur + s.periodMin), kind: 'class' }); cur += s.periodMin;
  }
  return out;
};

// Saturday runs shorter periods: same order of periods and breaks, with each period cut to the Saturday length.
export const saturdaySlots = (s: GenSettings, slots: GenSlot[]): GenSlot[] => {
  const sat = s.satPeriodMin ?? 30; let cur = toMin(s.start);
  return slots.map((x) => { const len = x.kind === 'class' ? sat : x.kind === 'lunch' ? s.lunchMin : s.washroomMin; const o = { ...x, start: fmt(cur), end: fmt(cur + len) }; cur += len; return o; });
};
const short = (t: string) => t.replace(/^0/, '').replace(' AM', '').replace(' PM', '');
const TONES = ['#fbd9bd', '#c9dcf0', '#d8e8c8', '#f1d3d6', '#f6e3a8', '#d9d2ec', '#cfe9e4'];

const DEFAULTS: GenSettings = { days: DAYS.slice(), start: '08:30', end: '15:30', periodMin: 50, lunchStart: '12:10', lunchMin: 50, washroomMin: 10, sectionIds: [], satPeriodMin: 30 };
export const loadBlank = (): { settings: GenSettings; slots: GenSlot[]; at: string } | null => { try { const v = localStorage.getItem(KEY); return v ? JSON.parse(v) : null; } catch { return null; } };

export const TimetableGenerator: React.FC<{ onBack: () => void }> = ({ onBack }) => {
  const sections = allSections();
  const [cfg, setCfg] = usePS<GenSettings>('timetable', 'gen', { ...DEFAULTS, sectionIds: sections.map((x) => x.id) });
  const [made, setMade] = useState(loadBlank());
  const [day, setDay] = useState<string>('Mon');
  const [mode, setMode] = useState<'Day' | 'Week'>('Day');
  const [weekSec, setWeekSec] = useState('');
  const [cells, setCells] = usePS<Record<string, string>>('timetable', 'cells', {});
  const [rooms, setRooms] = usePS<Record<string, string>>('timetable', 'rooms', {});
  const set = (p: Partial<GenSettings>) => setCfg({ ...cfg, ...p });
  const preview = useMemo(() => buildSlots(cfg), [cfg]);
  const problems = [
    toMin(cfg.end) <= toMin(cfg.start) && 'College end time must be after the start time.',
    (toMin(cfg.lunchStart) <= toMin(cfg.start) + cfg.periodMin) && 'Lunch should start after the first period.',
    toMin(cfg.lunchStart) + cfg.lunchMin >= toMin(cfg.end) && 'Lunch break must finish before the college ends.',
    cfg.days.length === 0 && 'Pick at least one working day.',
    cfg.sectionIds.length === 0 && 'Pick at least one class.',
  ].filter(Boolean) as string[];
  const generate = () => { const r = { settings: cfg, slots: buildSlots(cfg), at: new Date().toLocaleString() }; try { localStorage.setItem(KEY, JSON.stringify(r)); } catch { /* ignore */ } setMade(r); setDay(cfg.days[0] || 'Mon'); };
  const num = (k: 'periodMin' | 'lunchMin' | 'washroomMin', label: string, min: number, max: number, step = 5) => (
    <label className="text-xs font-semibold text-slate-600">{label}
      <input type="number" min={min} max={max} step={step} value={cfg[k]} onChange={(e) => set({ [k]: Math.max(min, Math.min(max, Number(e.target.value) || min)) } as Partial<GenSettings>)} className="mt-1 w-full px-3 py-2 text-sm rounded-xl border border-[#ded9cf] bg-white" />
    </label>
  );
  const time = (k: 'start' | 'end' | 'lunchStart', label: string) => (
    <label className="text-xs font-semibold text-slate-600">{label}
      <input type="time" value={cfg[k]} onChange={(e) => set({ [k]: e.target.value } as Partial<GenSettings>)} className="mt-1 w-full px-3 py-2 text-sm rounded-xl border border-[#ded9cf] bg-white" />
    </label>
  );
  return (
    <div className="space-y-6 max-w-7xl mx-auto">
      <PageHead title="Timetable generator" sub="Set the day, then generate blank timetables for the classes. Subjects are added afterwards." onBack={onBack} />
      <Card title="Settings">
        <div className="space-y-4">
          <div><p className="text-xs font-semibold text-slate-600 mb-1.5">Working days</p><div className="flex flex-wrap gap-2">{DAYS.map((d) => <Chip key={d} active={cfg.days.includes(d)} onClick={() => set({ days: cfg.days.includes(d) ? cfg.days.filter((x) => x !== d) : DAYS.filter((x) => x === d || cfg.days.includes(x)) })}>{d}</Chip>)}</div></div>
          <div className="grid grid-cols-2 lg:grid-cols-4 gap-3">{time('start', 'College starts')}{time('end', 'College ends')}{num('periodMin', 'Period length (minutes)', 20, 120)}<label className="text-xs font-semibold text-slate-600">Saturday period (minutes)<input type="number" min={20} max={120} step={5} value={cfg.satPeriodMin ?? 30} onChange={(e) => set({ satPeriodMin: Math.max(20, Math.min(120, Number(e.target.value) || 30)) })} className="mt-1 w-full px-3 py-2 text-sm rounded-xl border border-[#ded9cf] bg-white" /></label></div>
          <div className="grid grid-cols-2 lg:grid-cols-4 gap-3">{time('lunchStart', 'Lunch break starts')}{num('lunchMin', 'Lunch break (minutes)', 10, 90)}{num('washroomMin', 'Washroom break (minutes)', 0, 30)}<p className="text-[11px] text-slate-500 self-end pb-2">The washroom break is placed half-way between the college start and the lunch break.</p></div>
          <div>
            <div className="flex items-center justify-between mb-1.5"><p className="text-xs font-semibold text-slate-600">Classes ({cfg.sectionIds.length} of {sections.length})</p>
              <div className="flex gap-2"><button onClick={() => set({ sectionIds: sections.map((x) => x.id) })} className="text-[11px] font-semibold text-[#a3161b]">All</button><button onClick={() => set({ sectionIds: [] })} className="text-[11px] font-semibold text-slate-500">None</button></div></div>
            {getStandards().map((st) => (
              <div key={st.id} className="flex flex-wrap gap-1.5 mb-1.5 items-center"><span className="text-[11px] text-slate-500 w-20">{st.label}</span>
                {sections.filter((x) => x.std === st.id).map((x) => <Chip key={x.id} active={cfg.sectionIds.includes(x.id)} onClick={() => set({ sectionIds: cfg.sectionIds.includes(x.id) ? cfg.sectionIds.filter((i) => i !== x.id) : [...cfg.sectionIds, x.id] })}>{x.title.replace(/^\d+(st|nd|th) - /, '')}</Chip>)}</div>
            ))}
          </div>
        </div>
      </Card>
      <Card title="Day plan from these settings" right={<span className="text-xs text-slate-500">{preview.filter((s) => s.kind === 'class').length} periods a day</span>}>
        <div className="flex flex-wrap gap-2">{preview.map((s) => <span key={s.key} className={`px-3 py-1.5 rounded-xl text-xs border ${s.kind === 'class' ? 'bg-white border-[#ece4da] text-slate-700' : s.kind === 'lunch' ? 'bg-[#fbf3e4] border-[#e7d3b0] text-[#8a5a14]' : 'bg-[#eef4fb] border-[#c9dcf0] text-[#2d5d8a]'}`}><b>{s.label}</b> {s.start} - {s.end}</span>)}</div>
        {problems.length > 0 && <ul className="mt-3 text-xs text-red-600 space-y-0.5">{problems.map((p) => <li key={p}>{p}</li>)}</ul>}
        <button disabled={problems.length > 0} onClick={generate} className="mt-4 px-5 py-2.5 rounded-xl bg-[#a3161b] text-white text-sm font-semibold disabled:opacity-40">Generate blank timetable</button>
      </Card>
      {made && (() => {
        const rows = made.settings.sectionIds.map((id) => sections.find((x) => x.id === id)).filter((x): x is NonNullable<typeof x> => !!x);
        const regular = made.slots;
        const satur = saturdaySlots(made.settings, regular);
        const isSat = day === 'Sat';
        const shown = isSat ? satur : regular;
        const stds = [...new Set(rows.map((r) => r.std))];
        const classrooms = loadClassrooms();
        const weekRow = rows.find((r) => r.id === weekSec) || rows[0];
        const roomOf = (id: string, i: number) => rooms[id] ?? classrooms[i]?.name ?? '';
        const th = 'border border-slate-400 px-1 py-1 text-[11px] font-bold text-center align-middle';
        return (
          <Card title="Blank timetable" right={<span className="text-xs text-slate-500">Generated {made.at} · click any box to type a subject or teacher</span>}>
            <div className="flex flex-wrap items-center gap-x-6 gap-y-2 mb-3">
              <div role="tablist" aria-label="Timetable view" className="inline-flex rounded-xl border border-[#ded9cf] bg-white p-0.5">
                {(['Day', 'Week'] as const).map((m) => <button key={m} role="tab" aria-selected={mode === m} onClick={() => setMode(m)} className={`px-4 py-1.5 rounded-lg text-xs font-bold transition ${mode === m ? 'bg-[#a3161b] text-white' : 'text-slate-600 hover:text-[#a3161b]'}`}>{m}</button>)}
              </div>
              {mode === 'Day'
                ? <div className="flex flex-wrap gap-1.5">{made.settings.days.map((d) => <Chip key={d} active={day === d} onClick={() => setDay(d)}>{d}</Chip>)}</div>
                : <div className="flex flex-wrap gap-1.5">{rows.map((r) => <Chip key={r.id} active={weekRow.id === r.id} onClick={() => setWeekSec(r.id)}>{r.title.replace(/^(\d+)(st|nd|th) - /, '$1th ')}</Chip>)}</div>}
            </div>
            {mode === 'Week' ? (
              <div className="overflow-x-auto rounded-lg border border-slate-400 bg-white">
                <div className="bg-slate-200 text-center font-heading font-black text-lg py-1.5 border-b border-slate-400">WEEKLY TIME TABLE · {weekRow.title.replace(/^(\d+)(st|nd|th) - /, '$1th ').toUpperCase()}</div>
                <table className="border-collapse text-xs min-w-[900px] w-full">
                  <thead>
                    <tr>
                      <th className={`${th} bg-[#fde3c8] w-20`}>DAY</th>
                      {regular.map((x) => <th key={x.key} className={`${th} ${x.kind === 'class' ? 'bg-[#f3cfcf]' : 'bg-slate-300 w-8'}`}>{x.kind === 'class' ? <>{x.label}<span className="block font-medium text-slate-600">{short(x.start)} to {short(x.end)}</span></> : <span className="[writing-mode:vertical-rl] mx-auto">{x.label}</span>}</th>)}
                    </tr>
                  </thead>
                  <tbody>
                    {made.settings.days.map((d) => (
                      <tr key={d}>
                        <td className="border border-slate-400 px-2 py-2 font-bold bg-[#fde3c8] text-center">{d}{d === 'Sat' && <span className="block text-[10px] font-medium text-slate-600">{made.settings.satPeriodMin ?? 30} min periods</span>}</td>
                        {regular.map((x) => x.kind !== 'class'
                          ? <td key={x.key} className="border border-slate-400 bg-slate-300" />
                          : <td key={x.key} className="border border-slate-400 p-0"><input aria-label={`${d} ${x.label}`} value={cells[`${d}|${weekRow.id}|${x.key}`] || ''} onChange={(e) => setCells((p) => ({ ...p, [`${d}|${weekRow.id}|${x.key}`]: e.target.value }))} className="w-full min-w-[72px] bg-transparent text-center text-[11px] px-1 py-3 outline-none focus:bg-[#fff6e0]" /></td>)}
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            ) : (
            <div className="overflow-x-auto rounded-lg border border-slate-400 bg-white">              <div className="bg-slate-200 text-center font-heading font-black text-lg py-1.5 border-b border-slate-400">TIME TABLE UPDATED ON {new Date().toLocaleDateString('en-GB')} · {isSat ? 'SATURDAY' : day.toUpperCase()}</div>
              <table className="border-collapse text-xs min-w-[980px] w-full">
                <thead>
                  <tr>
                    <th rowSpan={2} className={`${th} bg-[#fde3c8] w-24`}>{made.settings.periodMin}MIN<br />(REGULAR)<br /><span className="font-semibold">{made.settings.satPeriodMin ?? 30}MIN<br />(SATURDAY)</span></th>
                    <th rowSpan={2} className={`${th} bg-[#e6efd3] w-20`}>ROOM NO</th>
                    {regular.map((x) => <th key={x.key} className={`${th} ${x.kind === 'class' ? 'bg-[#f3cfcf]' : 'bg-slate-300 w-8'} ${isSat ? 'font-medium text-slate-500' : ''}`}>{x.kind === 'class' ? `${short(x.start)} to ${short(x.end)}` : <span className="[writing-mode:vertical-rl] mx-auto">{x.label}</span>}</th>)}
                  </tr>
                  <tr>{satur.map((x) => <th key={x.key} className={`${th} ${x.kind === 'class' ? 'bg-[#f7e0e0]' : 'bg-slate-300'} ${isSat ? '' : 'font-medium text-slate-500'}`}>{x.kind === 'class' ? `${short(x.start)} to ${short(x.end)}` : ''}</th>)}</tr>
                </thead>
                <tbody>
                  {rows.map((r, i) => {
                    const tone = TONES[stds.indexOf(r.std) % TONES.length];
                    return (
                      <tr key={r.id}>
                        <td className="border border-slate-400 px-2 py-1.5 font-bold text-[13px] text-slate-900 whitespace-nowrap" style={{ background: tone }}>{r.title.replace(/^(\d+)(st|nd|th) - /, '$1th ')}</td>
                        <td className="border border-slate-400 p-0 bg-[#eef3e3]"><input aria-label={`Room for ${r.title}`} value={roomOf(r.id, i)} onChange={(e) => setRooms((p) => ({ ...p, [r.id]: e.target.value }))} className="w-full bg-transparent text-center text-[11px] font-bold px-1 py-2 outline-none focus:bg-white" /></td>
                        {shown.map((x) => x.kind !== 'class'
                          ? <td key={x.key} className="border border-slate-400 bg-slate-300" />
                          : <td key={x.key} className="border border-slate-400 p-0"><input aria-label={`${r.title} ${x.label}`} value={cells[`${day}|${r.id}|${x.key}`] || ''} onChange={(e) => setCells((p) => ({ ...p, [`${day}|${r.id}|${x.key}`]: e.target.value }))} className="w-full min-w-[64px] bg-transparent text-center text-[11px] px-1 py-2 outline-none focus:bg-[#fff6e0]" /></td>)}
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
            )}
            <p className="text-[11px] text-slate-500 mt-2">Grey columns are the washroom and lunch breaks. The top time row is the regular day, the second row is Saturday.</p>
          </Card>
        );
      })()}
    </div>
  );
};
