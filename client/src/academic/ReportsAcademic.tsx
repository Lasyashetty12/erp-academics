import React, { useCallback, useEffect, useMemo, useState } from 'react';
import { CalendarDays, CheckCircle2, FileSpreadsheet, Filter, LayoutGrid, Network, Pencil, RefreshCw, Settings, TrendingUp, User } from 'lucide-react';
import { apiFetch } from '../services/api';
import { usePS } from './persist';
import { Avatar, PageHead, SubjectIcon } from './ui';

// Reports are made by themselves: every test that has been conducted is a report named after the test. Tests that
// share a name and a date (one per subject) are one report with a column for each. See backend online_tests/views_reports.py.
interface TestCol { id: number; title: string; subject: string; mode: 'ONLINE' | 'OFFLINE'; status: string; total_marks: number; class_id: number; highest: number | null; average: number | null; appeared: number }
interface StudentRow { student_id: number; name: string; roll_number: number; photo_url: string; section_id: number; section: string; marks: Record<string, number | null>; total: number | null; rank: number | null }
interface Report { key: string; name: string; date: string; staff: string; sections: { id: number; name: string }[]; tests: TestCol[]; full_marks: number; students: StudentRow[]; highest: number | null; average: number | null; appeared: number }

const fmtDate = (iso: string) => { const [y, m, d] = iso.split('-'); return `${d}-${m}-${y}`; };
const colName = (t: TestCol) => t.subject || t.title;
const num = (v: number | null | undefined) => (v === null || v === undefined ? '—' : String(Math.round(v * 100) / 100));

export const ReportsAcademic: React.FC<{ onExit: () => void }> = ({ onExit }) => {
  const [reports, setReports] = useState<Report[] | null>(null);
  const [error, setError] = useState('');
  const [openKey, setOpenKey] = usePS<string | null>('reports', 'open', null);
  const load = useCallback(async () => {
    setError('');
    try { setReports((await apiFetch<{ reports: Report[] }>('/online-tests/reports/')).reports); }
    catch (e) { setReports([]); setError(e instanceof Error ? e.message : 'Could not load the reports.'); }
  }, []);
  useEffect(() => { void load(); }, [load]);
  const open = reports?.find((r) => r.key === openKey);

  return (
    <div className="space-y-5 max-w-[1500px] mx-auto">
      <PageHead title="Reports" sub="Test marks by class, made by themselves once a test is conducted" onBack={open ? () => setOpenKey(null) : onExit}
        crumbs={[{ label: 'Dashboard', onClick: onExit }, open ? { label: 'Reports', onClick: () => setOpenKey(null) } : { label: 'Reports' }, ...(open ? [{ label: open.name }] : [])]}
        right={<button onClick={() => void load()} className="inline-flex items-center gap-1.5 px-4 py-2 rounded-xl border border-[#ded9cf] bg-white text-xs font-semibold text-slate-700"><RefreshCw className="w-3.5 h-3.5" />Refresh</button>} />
      {error && <p className="rounded-xl bg-red-50 px-3 py-2 text-sm text-red-700">{error}</p>}
      {reports === null ? <p className="py-10 text-center text-sm text-slate-500">Loading reports…</p>
        : open ? <ReportTable report={open} onChanged={load} />
        : (
          <div className="space-y-3">
            {reports.length === 0 && !error && <div className="rounded-2xl bg-white p-6 text-sm text-slate-600">No reports yet. A report appears here by itself, named after the test, once a test has been conducted. Create tests on the <b>Tests</b> screen.</div>}
            {reports.map((r, i) => (
              <button key={r.key} onClick={() => setOpenKey(r.key)} className="mt-tile-card w-full text-left rounded-2xl bg-white p-4 sm:p-5 hover:shadow-md transition">
                <p className="text-base font-semibold text-slate-800">{i + 1}. {r.name}</p>
                <div className="mt-2 flex flex-wrap gap-x-6 gap-y-1.5 text-xs text-slate-600">
                  <span className="inline-flex items-center gap-1.5"><Network className="w-3.5 h-3.5 text-slate-500" />Sections: {r.sections.length}</span>
                  <span className="inline-flex items-center gap-1.5"><CheckCircle2 className="w-3.5 h-3.5 text-slate-500" />Tests: {r.tests.length}{r.tests.some((t) => t.subject) ? ` (${r.tests.map((t) => t.subject).filter(Boolean).join(', ')})` : ''}</span>
                  <span className="inline-flex items-center gap-1.5"><TrendingUp className="w-3.5 h-3.5 text-slate-500" />Appeared: {r.appeared} / {r.students.length} • Highest: {num(r.highest)} • Average: {num(r.average)} (out of {r.full_marks})</span>
                </div>
                <div className="mt-1.5 flex flex-wrap gap-x-8 gap-y-1.5 text-xs text-slate-600">
                  {r.staff && <span className="inline-flex items-center gap-1.5"><User className="w-3.5 h-3.5 text-slate-500" /><b className="font-semibold">Staff Created:</b> {r.staff}</span>}
                  <span className="inline-flex items-center gap-1.5"><CalendarDays className="w-3.5 h-3.5 text-slate-500" /><b className="font-semibold">Date:</b> {fmtDate(r.date)}</span>
                </div>
              </button>
            ))}
          </div>
        )}
    </div>
  );
};

// ---------- report table ----------
const Menu: React.FC<{ icon: React.ReactNode; title: string; children: (close: () => void) => React.ReactNode }> = ({ icon, title, children }) => {
  const [open, setOpen] = useState(false);
  return (
    <div className="relative">
      <button onClick={() => setOpen(!open)} title={title} className={`w-10 h-9 rounded-lg inline-flex items-center justify-center text-white transition ${open ? 'bg-[#6e0d12]' : 'bg-[#a3161b] hover:bg-[#8c1118]'}`}>{icon}</button>
      {open && (<><div className="fixed inset-0 z-30" onClick={() => setOpen(false)} /><div className="absolute right-0 mt-2 z-40 w-60 rounded-xl bg-white border border-[#ece4da] shadow-xl py-2">{children(() => setOpen(false))}</div></>)}
    </div>
  );
};
const MenuHead: React.FC<{ children: React.ReactNode }> = ({ children }) => <p className="px-4 pt-2 pb-1 text-[10px] font-bold tracking-wide text-slate-500 uppercase">{children}</p>;
const subjIcon = (n: string) => (n === 'Botany' || n === 'Zoology' ? 'Biology' : n);
const MenuItem: React.FC<{ active?: boolean; color?: string; subject?: string; onClick: () => void; children: React.ReactNode }> = ({ active, color = '#a3161b', subject, onClick, children }) => (
  <button onClick={onClick} className={`w-full flex items-center gap-3 px-4 py-1.5 text-sm text-left hover:bg-[#fff6f4] ${active ? 'bg-[#fff1ee] font-semibold text-[#8c1118]' : 'text-slate-700'}`}>
    {subject ? <SubjectIcon subject={subjIcon(subject)} className="w-6 h-6 shrink-0" /> : <i className="w-3.5 h-3.5 rounded-full shrink-0" style={{ background: color }} />}{children}
  </button>
);

const ReportTable: React.FC<{ report: Report; onChanged: () => Promise<void> }> = ({ report, onChanged }) => {
  const [subj, setSubj] = useState('All');
  const [showAvg, setShowAvg] = useState(true); const [showSubj, setShowSubj] = useState(true); const [showTotal, setShowTotal] = useState(true);
  const [only, setOnly] = useState<number | null>(null);
  const [editing, setEditing] = useState(false);
  const cols = report.tests.filter((t) => subj === 'All' || colName(t) === subj);
  const rows = useMemo(() => report.students.filter((s) => only === null || s.section_id === only), [report, only]);
  const total = (s: StudentRow) => { const v = cols.map((c) => s.marks[String(c.id)]).filter((x): x is number => x !== null && x !== undefined); return v.length ? v.reduce((a, b) => a + b, 0) : null; };
  const fullOf = cols.reduce((a, c) => a + c.total_marks, 0);
  const stat = (get: (s: StudentRow) => number | null) => { const v = rows.map(get).filter((x): x is number => x !== null); return v.length ? { hi: Math.max(...v), avg: v.reduce((a, b) => a + b, 0) / v.length } : { hi: null, avg: null }; };

  const download = () => {
    const esc = (v: unknown) => String(v ?? '').replace(/&/g, '&amp;').replace(/</g, '&lt;');
    const head = ['SlNo', 'Student', 'Roll No', 'Section', ...cols.map(colName), 'Total', 'Percent', 'Rank'];
    const body = rows.map((r, i) => { const t = total(r); return [i + 1, r.name, r.roll_number, r.section, ...cols.map((c) => num(r.marks[String(c.id)])), num(t), t === null || !fullOf ? '—' : `${Math.round((t / fullOf) * 1000) / 10}%`, r.rank ?? '—']; });
    const html = `<html><head><meta charset="utf-8"></head><body><table border="1"><tr>${head.map((h) => `<th>${esc(h)}</th>`).join('')}</tr>${body.map((r) => `<tr>${r.map((c) => `<td>${esc(c)}</td>`).join('')}</tr>`).join('')}</table></body></html>`;
    const a = document.createElement('a'); a.href = URL.createObjectURL(new Blob([html], { type: 'application/vnd.ms-excel' })); a.download = `${report.name.replace(/[^a-z0-9]+/gi, '-')}.xls`; a.click(); URL.revokeObjectURL(a.href);
  };

  const th = 'px-2 py-2 text-[11px] font-semibold text-[#4a0709] bg-[#f3e3c4] border-b border-[#e6cf9f] text-center';
  const sub = (v: string) => <span className="block text-[9px] font-normal text-slate-500">({v})</span>;
  const cell = 'px-2 py-2.5 text-center text-xs text-slate-700';
  const subjects = [...new Set(report.tests.map(colName))];
  return (
    <div className="space-y-3">
      <div className="flex items-center justify-between gap-3 flex-wrap">
        <h2 className="text-base font-bold font-heading text-slate-900">{report.name}</h2>
        <div className="flex gap-2">
          <Menu icon={<LayoutGrid className="w-4 h-4" />} title="Subjects">{(close) => (<>
            <MenuHead>Test subjects</MenuHead>
            <MenuItem active={subj === 'All'} onClick={() => { setSubj('All'); close(); }}>All</MenuItem>
            {subjects.map((n) => <MenuItem key={n} active={subj === n} subject={n} onClick={() => { setSubj(n); close(); }}>{n}</MenuItem>)}
          </>)}</Menu>
          <Menu icon={<Filter className="w-4 h-4" />} title="Filters">{() => (<>
            <MenuHead>Filters</MenuHead>
            <MenuItem active={showAvg} color="#f59e0b" onClick={() => setShowAvg(!showAvg)}>Average</MenuItem>
            <MenuItem active={showSubj} color="#e0457b" onClick={() => setShowSubj(!showSubj)}>Test Subjects wise</MenuItem>
            <MenuItem active={showTotal} color="#22a559" onClick={() => setShowTotal(!showTotal)}>Total Marks (Sum) wise</MenuItem>
            <MenuHead>Other filters</MenuHead>
            <MenuItem active={only === null} color="#6b7280" onClick={() => setOnly(null)}>All sections</MenuItem>
            {report.sections.map((s) => <MenuItem key={s.id} active={only === s.id} color="#6b7280" onClick={() => setOnly(s.id)}>{s.name}</MenuItem>)}
          </>)}</Menu>
          <Menu icon={<Settings className="w-4 h-4" />} title="Settings">{(close) => (<>
            <MenuItem color="#3b82f6" onClick={() => { setEditing(true); close(); }}><span className="inline-flex items-center gap-2"><Pencil className="w-3.5 h-3.5" />Edit marks</span></MenuItem>
            <MenuItem color="#22a559" onClick={() => { download(); close(); }}><span className="inline-flex items-center gap-2"><FileSpreadsheet className="w-3.5 h-3.5" />Download Excel</span></MenuItem>
          </>)}</Menu>
        </div>
      </div>
      <div className="rounded-2xl border border-[#ece4da] bg-white overflow-x-auto">
        <table className="min-w-[900px] w-full border-collapse">
          <thead>
            <tr>
              <th rowSpan={2} className={th}>SlNo</th><th rowSpan={2} className={`${th} text-left min-w-[220px]`}>Student{sub(String(rows.length))}</th>
              <th rowSpan={2} className={th}>Section{sub(String(report.sections.length))}</th>
              <th colSpan={(showSubj ? cols.length : 0) + (showTotal ? 3 : 0)} className={`${th} !bg-[#ecd3a2]`}>Tests</th>
            </tr>
            <tr>
              {showSubj && cols.map((c) => <th key={c.id} className={th}><span className="inline-flex flex-col items-center gap-0.5">{c.subject && <SubjectIcon subject={subjIcon(c.subject)} className="w-5 h-5" />}{colName(c)}</span>{sub(String(c.total_marks))}</th>)}
              {showTotal && <><th className={th}>Total{sub(String(fullOf))}</th><th className={th}>%{sub('of total')}</th><th className={th}>Rank</th></>}
            </tr>
          </thead>
          <tbody>
            {showAvg && [['Highest', true], ['Average', false]].map(([label, hi]) => (
              <tr key={label as string} className="border-b border-[#f3ede6]">
                <td colSpan={3} className="px-3 py-1.5 text-right text-[10px] text-slate-500">{label as string}</td>
                {showSubj && cols.map((c) => { const s = stat((r) => r.marks[String(c.id)] ?? null); return <td key={c.id} className={`${cell} font-semibold`}>{num(hi ? s.hi : s.avg === null ? null : Math.round(s.avg))}</td>; })}
                {showTotal && <><td className={`${cell} font-bold`}>{(() => { const s = stat(total); return num(hi ? s.hi : s.avg === null ? null : Math.round(s.avg)); })()}</td><td className={cell} /><td className={cell} /></>}
              </tr>))}
            {rows.length === 0 && <tr><td colSpan={9} className="px-3 py-8 text-center text-sm text-slate-500">No students in this selection.</td></tr>}
            {rows.map((r, i) => { const t = total(r); return (
              <tr key={r.student_id} className={i % 2 ? 'bg-[#fffaf2]' : 'bg-white'}>
                <td className={cell}>{i + 1}</td>
                <td className="px-2 py-2"><span className="inline-flex items-center gap-2.5"><Avatar name={r.name} src={r.photo_url || undefined} size={34} /><span><b className="block text-xs text-slate-800 font-semibold">{r.name}</b><span className="text-[10px] text-slate-500">Roll No: {r.roll_number}</span></span></span></td>
                <td className={cell}>{r.section}</td>
                {showSubj && cols.map((c) => <td key={c.id} className={cell}>{c.id && String(c.id) in r.marks ? num(r.marks[String(c.id)]) : '—'}</td>)}
                {showTotal && <><td className={`${cell} font-bold`}>{num(t)}</td><td className={cell}>{t === null || !fullOf ? '—' : `${Math.round((t / fullOf) * 1000) / 10}%`}</td><td className={cell}>{r.rank ?? '—'}</td></>}
              </tr>); })}
          </tbody>
        </table>
      </div>
      {editing && <MarksModal report={report} onClose={() => setEditing(false)} onSaved={async () => { setEditing(false); await onChanged(); }} />}
    </div>
  );
};

const MarksModal: React.FC<{ report: Report; onClose: () => void; onSaved: () => Promise<void> }> = ({ report, onClose, onSaved }) => {
  const [testId, setTestId] = useState(report.tests[0].id);
  const test = report.tests.find((t) => t.id === testId)!;
  const students = report.students.filter((s) => s.section_id === test.class_id);
  const [vals, setVals] = useState<Record<number, string>>({});
  const [busy, setBusy] = useState(false); const [err, setErr] = useState('');
  useEffect(() => { setVals(Object.fromEntries(students.map((s) => [s.student_id, s.marks[String(testId)] === null || s.marks[String(testId)] === undefined ? '' : String(s.marks[String(testId)])]))); setErr(''); }, [testId]); // eslint-disable-line react-hooks/exhaustive-deps
  const save = async () => {
    setBusy(true); setErr('');
    try {
      await apiFetch(`/online-tests/${testId}/marks/`, { method: 'PUT', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ marks: Object.fromEntries(Object.entries(vals).map(([k, v]) => [k, v.trim() === '' ? null : Number(v)])) }) });
      await onSaved();
    } catch (e) { setErr(e instanceof Error ? e.message : 'Could not save the marks.'); } finally { setBusy(false); }
  };
  return (
    <div className="fixed inset-0 z-[80] bg-black/40 flex items-center justify-center p-4" onClick={onClose}>
      <div className="bg-white rounded-3xl p-5 w-full max-w-lg max-h-[90vh] overflow-y-auto" onClick={(e) => e.stopPropagation()}>
        <h3 className="text-base font-bold font-heading text-slate-900">Edit marks</h3>
        <p className="text-xs text-slate-500">{report.name}. Leave a box empty for a student who was absent.</p>
        {report.tests.length > 1 && (
          <label className="block mt-3 text-xs text-slate-500">Test
            <select value={testId} onChange={(e) => setTestId(Number(e.target.value))} className="mt-1 w-full px-3 py-2.5 rounded-xl border border-[#ded9cf] text-sm text-slate-900">
              {report.tests.map((t) => <option key={t.id} value={t.id}>{colName(t)} (out of {t.total_marks})</option>)}
            </select>
          </label>)}
        <div className="mt-3 divide-y divide-[#f3ede6]">
          {students.map((s) => (
            <label key={s.student_id} className="flex items-center justify-between gap-3 py-1.5 text-sm text-slate-800">
              <span>{s.roll_number}. {s.name}</span>
              <input type="number" step="0.5" value={vals[s.student_id] ?? ''} onChange={(e) => setVals({ ...vals, [s.student_id]: e.target.value })} aria-label={`Marks for ${s.name}`}
                className="w-24 px-3 py-1.5 rounded-xl border border-[#ded9cf] text-sm text-right" />
            </label>))}
        </div>
        {err && <p className="mt-3 text-sm text-red-700">{err}</p>}
        <div className="mt-5 flex justify-end gap-3">
          <button onClick={onClose} className="px-4 py-2 rounded-xl border border-[#ded9cf] text-xs font-semibold text-slate-600">Cancel</button>
          <button disabled={busy} onClick={() => void save()} className="px-4 py-2 rounded-xl bg-[#a3161b] text-white text-xs font-semibold disabled:opacity-50">{busy ? 'Saving…' : 'Save marks'}</button>
        </div>
      </div>
    </div>
  );
};
