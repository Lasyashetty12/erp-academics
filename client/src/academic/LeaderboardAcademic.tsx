import React, { useEffect, useMemo, useState } from 'react';
import { Download, Trophy } from 'lucide-react';
import { apiFetch } from '../services/api';
import { Avatar, Card, Chip, Empty, PageHead, TabBar } from './ui';
import { usePS } from './persist';

// Cumulative ranking across every exam, read from the database (/api/exams/leaderboard).
const STREAMS = ['PCMB', 'PCMC'];
const TABS = ['Class', 'Sections', 'NEET', 'JEE', 'KCET'];
// The database does not record batches yet, so these tabs have no rows.
const BATCH_TABS = ['NEET', 'JEE', 'KCET'];
const DASH = '—';

interface ClassRow { id: number; name: string; code: string; standard: string; stream: string; section: string }
interface BoardRow {
  rank: number; id: number; name: string; class_code: string; section: string; stream: string;
  roll_number: number; marks: number; max_marks: number; tests: number; percent: number; percentile: number;
  accuracy?: number | null; speed?: number | null;
}

// Saves rows as a CSV file. Quotes are doubled so names with commas stay in one cell.
const csvCell = (v: string | number) => `"${String(v).replace(/"/g, '""')}"`;
const saveCsv = (name: string, rows: (string | number)[][]) => {
  const text = rows.map((r) => r.map(csvCell).join(',')).join('\r\n');
  const url = URL.createObjectURL(new Blob(['﻿' + text], { type: 'text/csv;charset=utf-8' }));
  const a = document.createElement('a');
  a.href = url;
  a.download = name;
  document.body.appendChild(a);
  a.click();
  a.remove();
  URL.revokeObjectURL(url);
};

const HEAD = ['Rank', 'Student', 'Section', 'Roll', 'Marks', 'Max marks', 'Tests', 'Percentage', 'Percentile', 'Accuracy', 'Speed (Q/H)'];
const cells = (r: BoardRow) => [
  r.rank, r.name, `${r.class_code}`, r.roll_number, r.marks, r.max_marks, r.tests,
  `${r.percent.toFixed(2)}%`, `${r.percentile.toFixed(1)}%`, r.accuracy == null ? '' : `${r.accuracy}%`, r.speed == null ? '' : r.speed,
];

export const LeaderboardAcademic: React.FC<{ onExit: () => void; only?: string[] }> = ({ onExit }) => {
  const [std, setStd] = usePS<string>('leaderboard', 'std', 'All');
  const [stream, setStream] = usePS<string>('leaderboard', 'stream', 'PCMB');
  const [tab, setTab] = usePS<string>('leaderboard', 'tab', 'Class');
  const [secId, setSecId] = usePS<string>('leaderboard', 'sec', '');
  const [classes, setClasses] = useState<ClassRow[] | null>(null);
  const [rows, setRows] = useState<BoardRow[] | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    apiFetch<{ results: ClassRow[] }>('/academics/classes?page_size=50&page=1')
      .then((r) => setClasses(r.results))
      .catch((e: Error) => setError(e.message));
  }, []);

  const standards = useMemo(() => [...new Set((classes ?? []).map((c) => c.standard).filter(Boolean))].sort(), [classes]);
  const sectionList = useMemo(() => (classes ?? []).filter((c) => std === 'All' || c.standard === std), [classes, std]);
  const activeSec = sectionList.find((c) => String(c.id) === secId) ?? sectionList[0];

  // Whichever tab is open decides the filter sent to the database.
  const query = useMemo(() => {
    const p = new URLSearchParams();
    if (std !== 'All') p.set('standard', std);
    if (tab === 'Class') p.set('stream', stream);
    if (tab === 'Sections' && activeSec) p.set('school_class', String(activeSec.id));
    // NEET / JEE / KCET: only the exams and tests of that name, so only students who sat them are ranked
    if (BATCH_TABS.includes(tab)) p.set('exam', tab);
    return p.toString();
  }, [std, stream, tab, activeSec]);

  useEffect(() => {
    if (tab === 'Sections' && !activeSec) { setRows([]); return; }
    let live = true;
    setRows(null);
    apiFetch<{ students: BoardRow[] }>(`/exams/leaderboard?${query}`)
      .then((r) => { if (live) setRows(r.students); })
      .catch((e: Error) => { if (live) setError(e.message || 'Could not load the leaderboard'); });
    return () => { live = false; };
  }, [query, tab, activeSec]);

  const download = (name: string, list: BoardRow[]) => saveCsv(name, [HEAD, ...list.map(cells)]);

  return (
    <div className="space-y-5 max-w-7xl mx-auto">
      <PageHead title="Leaderboard" sub={`Manchester PU College · ${rows?.length ?? 0} students · all exams so far`} onBack={onExit} right={<Trophy className="w-6 h-6 text-[#c28535]" />} />
      <TabBar items={TABS} value={tab} onChange={setTab} />
      <div className="flex flex-wrap items-center gap-2">
        {['All', ...standards].map((id) => <Chip key={id} active={std === id} onClick={() => setStd(id)}>{id === 'All' ? 'All classes' : `Class ${id}`}</Chip>)}
        {tab === 'Class' && (
          <select value={stream} onChange={(e) => setStream(e.target.value)} className="ml-auto bg-[#a3161b] text-white text-xs font-bold rounded-lg px-3 py-2 outline-none" aria-label="Stream">
            {STREAMS.map((s) => <option key={s} value={s}>{s}</option>)}
          </select>
        )}
      </div>
      {tab === 'Sections' && (
        <div className="flex flex-wrap gap-2">
          {sectionList.map((s) => <Chip key={s.id} active={activeSec?.id === s.id} onClick={() => setSecId(String(s.id))}>{s.name}</Chip>)}
          {sectionList.length === 0 && <p className="text-xs text-slate-500">No sections in this class.</p>}
        </div>
      )}
      {BATCH_TABS.includes(tab) && <p className="text-xs text-slate-500">Ranked by marks in the {tab} exams and tests only. Students who did not sit them are not listed.</p>}
      {error && <Empty text={`Could not load the leaderboard: ${error}`} />}
      <div className="flex justify-end">
        <button onClick={() => download(`leaderboard-${tab.toLowerCase()}-${std}.csv`, rows ?? [])} disabled={!rows || rows.length === 0}
          className="inline-flex items-center gap-1.5 px-3 py-2 rounded-xl bg-[#a3161b] text-white text-xs font-semibold disabled:opacity-40"><Download className="w-3.5 h-3.5" />Download all (CSV)</button>
      </div>
      <Card className="!p-0 overflow-hidden">
        <div className="overflow-x-auto">
          <table className="w-full text-sm text-center">
            <thead>
              <tr className="bg-[#f3e4e0] text-[#5a1d1d] text-xs font-bold">
                {['Rank', 'Student', 'Roll', 'Marks', 'Tests', 'Percentage', 'Accuracy', 'Percentile', 'Speed', 'CSV'].map((h, i) => <th key={h} className={`py-3 px-3 ${i === 1 ? 'text-left' : ''}`}>{h}</th>)}
              </tr>
            </thead>
            <tbody>
              {rows === null && <tr><td colSpan={10} className="py-10 text-slate-500">Loading…</td></tr>}
              {(rows ?? []).map((r, i) => (
                <tr key={r.id} className={`border-t border-[#f0ebe4] ${i % 2 ? 'bg-[#fcf6f3]' : 'bg-white'}`}>
                  <td className="py-2.5 px-3 font-semibold text-slate-700">{r.rank}</td>
                  <td className="px-3 text-left"><span className="inline-flex items-center gap-2.5"><Avatar name={r.name} pid={String(r.id)} size={34} /><span><b className="block text-[13px] text-slate-900">{r.name}</b><span className="text-[10px] text-slate-500">{r.class_code}</span></span></span></td>
                  <td className="px-3 text-slate-600">{r.roll_number}</td>
                  <td className="px-3">{r.marks} / {r.max_marks}</td>
                  <td className="px-3">{r.tests}</td>
                  <td className="px-3 font-semibold">{r.percent.toFixed(2)}%</td>
                  <td className={`px-3 ${r.accuracy == null ? 'text-slate-400' : ''}`}>{r.accuracy == null ? DASH : `${r.accuracy}%`}</td>
                  <td className="px-3">{r.percentile.toFixed(1)}%</td>
                  <td className={`px-3 ${r.speed == null ? 'text-slate-400' : ''}`}>{r.speed == null ? DASH : r.speed}</td>
                  <td className="px-3"><button onClick={() => download(`leaderboard-${r.name.replace(/[^A-Za-z0-9]+/g, '-')}.csv`, [r])} title={`Download ${r.name}`} className="p-1.5 rounded-lg border border-[#ded9cf] text-slate-600 hover:text-[#a3161b] hover:border-[#d9a85a]"><Download className="w-3.5 h-3.5" /></button></td>
                </tr>
              ))}
              {rows !== null && rows.length === 0 && <tr><td colSpan={10} className="py-10 text-slate-500">{BATCH_TABS.includes(tab) ? `No ${tab} test results yet. A test counts here when ${tab} is in its name.` : 'No marks entered for this selection yet.'}</td></tr>}
            </tbody>
          </table>
        </div>
      </Card>
    </div>
  );
};
