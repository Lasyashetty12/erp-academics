import React, { useMemo, useState } from 'react';
import { Save } from 'lucide-react';
import { showToast } from '../utils/toast';
import { Avatar, Card, Chip, PageHead, PickCard, StandardIcon } from '../academic/ui';
import { allSections, getStandards, getStudents, sectionById, standardTotals, staffById, type SectionDef } from '../academic/sampleData';
import { BoardExamMarks, loadBoardMarks, markId, saveBoardMark } from '../academic/boardMarksStore';

const EXTRA_SUBJECTS = ['English', 'Kannada', 'Hindi', 'Sanskrit'];
const field = 'w-full mt-1 bg-slate-50 border border-slate-200 rounded-xl px-3 py-2.5 text-sm outline-none focus:border-indigo-400';
const subjectsOf = (sec: SectionDef) => [...new Set([...sec.subjects, ...EXTRA_SUBJECTS])] as string[];
const pctOf = (v: number, max: number) => Math.round((v / max) * 1000) / 10;

type Step = 'class' | 'section' | 'details' | 'entry';
interface Details { examName: string; academicYear: string; date: string; subject: string; max: number; passing: number }
const blankDetails = (): Details => ({ examName: '', academicYear: '2026-27', date: new Date().toISOString().slice(0, 10), subject: '', max: 100, passing: 35 });

// ---------------- enter marks: class > section > exam details > student list ----------------
const MarksWizard: React.FC<{ onExit: () => void }> = ({ onExit }) => {
  const standards = getStandards();
  const [step, setStep] = useState<Step>('class');
  const [stdId, setStdId] = useState('');
  const [secId, setSecId] = useState('');
  const [d, setD] = useState<Details>(blankDetails);
  const std = standards.find((s) => s.id === stdId);
  const sec = secId ? sectionById(secId) : undefined;
  const pastNames = useMemo(() => [...new Set(loadBoardMarks().map((x) => x.examName))], []);

  const crumbs = [
    { label: 'Board marks', onClick: () => setStep('class') },
    ...(std ? [{ label: std.label, onClick: () => setStep('section') }] : []),
    ...(sec ? [{ label: sec.title, onClick: () => setStep('details') }] : []),
  ];

  if (step === 'entry' && sec) {
    return <MarksEntry sec={sec} d={d} onBack={() => setStep('details')} onAnother={() => { setD({ ...d, subject: '' }); setStep('details'); }} />;
  }

  if (step === 'class') {
    const total = standards.reduce((a, s) => a + standardTotals(s).students, 0);
    return (
      <div className="space-y-5">
        <p className="text-sm text-slate-600">{allSections().length} sections · {total} students. Choose a class to enter board exam marks for.</p>
        <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
          {standards.map((s) => { const t = standardTotals(s); return <PickCard key={s.id} icon={<StandardIcon id={s.id} />} title={s.full} lines={[`${t.classes} Classes`, `${t.students} Students`]} onClick={() => { setStdId(s.id); setStep('section'); }} />; })}
        </div>
      </div>
    );
  }

  if (step === 'section' && std) {
    const t = standardTotals(std);
    const secs = std.streams.flatMap((st) => st.batches.flatMap((b) => b.sections));
    return (
      <div className="space-y-5">
        <PageHead title={std.full} sub={`${t.classes} Classes · ${t.students} Students`} onBack={() => setStep('class')} crumbs={crumbs} />
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-4">
          {secs.map((s) => {
            const ct = staffById(s.classTeacherId);
            return (
              <button key={s.id} onClick={() => { setSecId(s.id); setStep('details'); }} className="mt-tile mt-tile-card text-left rounded-2xl bg-white p-4">
                <p className="text-sm font-bold text-slate-900 font-heading">{s.title}</p>
                {ct && <div className="flex items-center gap-3 mt-4"><Avatar name={ct.name} size={42} /><div className="min-w-0"><p className="text-xs font-semibold text-slate-800 truncate">{ct.name}</p><p className="text-[11px] text-slate-500">Class teacher</p></div></div>}
                <p className="mt-4 text-xs text-slate-600">Total students: <b className="text-slate-900">{s.count}</b></p>
              </button>
            );
          })}
        </div>
      </div>
    );
  }

  if (step === 'details' && sec) {
    const start = (e: React.FormEvent) => {
      e.preventDefault();
      if (!d.examName.trim() || !d.subject) return;
      if (d.passing > d.max) { showToast('Passing marks cannot be more than the maximum marks.', 'error'); return; }
      setStep('entry');
    };
    return (
      <div className="space-y-5">
        <PageHead title="Exam details" sub={`${sec.title} · ${sec.count} students. Fill these in, then you will see the student list.`} onBack={() => setStep('section')} crumbs={crumbs} />
        <form onSubmit={start} className="bg-white rounded-2xl border border-slate-200 p-5 space-y-4 max-w-2xl">
          <div className="grid sm:grid-cols-2 gap-4">
            <label className="block text-xs font-semibold text-slate-600 sm:col-span-2">Exam name
              <input required list="board-exam-names" value={d.examName} onChange={(e) => setD({ ...d, examName: e.target.value })} placeholder="e.g. Cycle 1 or Preparatory Exam" className={field} />
              <datalist id="board-exam-names">{pastNames.map((n) => <option key={n} value={n} />)}</datalist>
            </label>
            <label className="block text-xs font-semibold text-slate-600">Exam date<input required type="date" value={d.date} onChange={(e) => setD({ ...d, date: e.target.value })} className={field} /></label>
            <label className="block text-xs font-semibold text-slate-600">Academic year<input value={d.academicYear} onChange={(e) => setD({ ...d, academicYear: e.target.value })} className={field} /></label>
            <label className="block text-xs font-semibold text-slate-600 sm:col-span-2">Subject
              <select required value={d.subject} onChange={(e) => setD({ ...d, subject: e.target.value })} className={field}>
                <option value="">Select subject</option>
                {subjectsOf(sec).map((s) => <option key={s} value={s}>{s}</option>)}
              </select>
            </label>
            <label className="block text-xs font-semibold text-slate-600">Max marks<input required type="number" min={1} value={d.max} onChange={(e) => setD({ ...d, max: Number(e.target.value) })} className={field} /></label>
            <label className="block text-xs font-semibold text-slate-600">Passing marks<input required type="number" min={0} value={d.passing} onChange={(e) => setD({ ...d, passing: Number(e.target.value) })} className={field} /></label>
          </div>
          <button className="px-5 py-2.5 bg-indigo-600 hover:bg-indigo-700 text-white font-bold rounded-xl text-xs">Show student list</button>
        </form>
      </div>
    );
  }
  return <button onClick={onExit} className="text-xs font-semibold text-[#a3161b]">Back</button>;
};

const MarksEntry: React.FC<{ sec: SectionDef; d: Details; onBack: () => void; onAnother: () => void }> = ({ sec, d, onBack, onAnother }) => {
  const id = markId(sec.id, d.examName, d.subject);
  const students = useMemo(() => getStudents(sec.id).filter((s) => s.active), [sec.id]);
  const [vals, setVals] = useState<Record<string, string>>(() => {
    const prev = loadBoardMarks().find((x) => x.id === id);
    const out: Record<string, string> = {};
    students.forEach((s) => { const v = prev?.marks[s.id]; out[s.id] = v == null ? '' : String(v); });
    return out;
  });
  const [saved, setSaved] = useState(false);
  const num = (s: string) => (s.trim() === '' ? null : Number(s));
  const bad = (v: number | null) => v != null && (Number.isNaN(v) || v < 0 || v > d.max);
  const entered = students.map((s) => num(vals[s.id])).filter((v): v is number => v != null && !bad(v));
  const avg = entered.length ? pctOf(entered.reduce((a, b) => a + b, 0) / entered.length, d.max) : null;
  const passed = entered.filter((v) => v >= d.passing).length;
  const save = () => {
    const wrong = students.find((s) => bad(num(vals[s.id])));
    if (wrong) { showToast(`Marks must be between 0 and ${d.max}. Check ${wrong.name}.`, 'error'); return; }
    if (!entered.length) { showToast('Enter marks for at least one student first.', 'error'); return; }
    const marks: Record<string, number | null> = {};
    students.forEach((s) => { marks[s.id] = num(vals[s.id]); });
    saveBoardMark({ id, examName: d.examName.trim(), academicYear: d.academicYear, date: d.date, subject: d.subject, max: d.max, passing: d.passing, sectionId: sec.id, marks, savedAt: new Date().toISOString() } as BoardExamMarks);
    setSaved(true); showToast('Marks saved', 'success');
  };
  return (
    <div className="space-y-5 max-w-5xl mx-auto">
      <PageHead title={`${d.examName}: ${d.subject}`} sub={`${sec.title} · ${d.date} · Max ${d.max} · Pass ${d.passing}`} onBack={onBack}
        right={<><button onClick={onAnother} className="px-4 py-2 border border-slate-200 bg-white text-slate-700 font-bold rounded-xl text-xs hover:bg-slate-50">Enter another subject</button>
          <button onClick={save} className="flex items-center gap-1.5 px-4 py-2 bg-emerald-600 hover:bg-emerald-700 text-white font-bold rounded-xl text-xs"><Save className="w-3.5 h-3.5" /> Save marks</button></>} />
      {(saved || entered.length > 0) && (
        <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 text-center">
          {[['Marks entered', `${entered.length} / ${students.length}`], ['Class average', avg == null ? '-' : `${avg}%`], ['Passed', `${passed}`], ['Below pass mark', `${entered.length - passed}`]].map(([k, v]) => (
            <div key={k} className="rounded-2xl bg-white border border-slate-200 p-3"><div className="text-[11px] font-bold text-slate-500">{k}</div><div className="text-lg font-extrabold text-slate-900">{v}</div></div>
          ))}
        </div>
      )}
      <div className="bg-white rounded-2xl border border-slate-200 overflow-hidden">
        <div className="overflow-x-auto">
          <table className="w-full text-xs min-w-[560px]">
            <thead className="bg-slate-50 text-slate-500"><tr><th className="text-left p-3 w-14">Sl No</th><th className="text-left p-3">Roll No.</th><th className="text-left p-3">Name</th><th className="text-left p-3">Marks (/{d.max})</th><th className="text-left p-3">Percentage</th></tr></thead>
            <tbody>
              {students.map((s, i) => {
                const v = num(vals[s.id]); const isBad = bad(v);
                return (
                  <tr key={s.id} className="border-t border-slate-50">
                    <td className="p-3 tabular-nums text-slate-500">{i + 1}</td><td className="p-3 font-mono">{s.roll}</td><td className="p-3 font-semibold">{s.name}</td>
                    <td className="p-3"><input type="number" inputMode="decimal" min={0} max={d.max} step="0.5" value={vals[s.id]} aria-label={`Marks for ${s.name}`} onChange={(e) => { setSaved(false); setVals((p) => ({ ...p, [s.id]: e.target.value })); }} className={`w-20 bg-slate-50 border rounded-lg px-2 py-1 text-xs outline-none ${isBad ? 'border-rose-400' : 'border-slate-200'}`} /></td>
                    <td className={`p-3 font-bold tabular-nums ${v == null ? 'text-slate-300' : isBad ? 'text-rose-600' : v >= d.passing ? 'text-emerald-700' : 'text-amber-700'}`}>{v == null || isBad ? '-' : `${pctOf(v, d.max)}%`}</td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
};

// ---------------- exam cycles: marks that were entered, view only ----------------
const CyclesView: React.FC<{ onEnter: () => void }> = ({ onEnter }) => {
  const records = useMemo(() => loadBoardMarks(), []);
  const names = [...new Set(records.map((r) => r.examName))];
  const [exam, setExam] = useState('');
  const [secId, setSecId] = useState('');
  const [subject, setSubject] = useState('');
  if (!names.length) {
    return <Card><p className="py-8 text-center text-sm text-slate-500">No marks have been entered yet. <button onClick={onEnter} className="font-semibold text-[#a3161b] hover:underline">Enter marks</button></p></Card>;
  }
  const curExam = names.includes(exam) ? exam : names[0];
  const ofExam = records.filter((r) => r.examName === curExam);
  const secIds = [...new Set(ofExam.map((r) => r.sectionId))];
  const curSec = secIds.includes(secId) ? secId : secIds[0];
  const ofSec = ofExam.filter((r) => r.sectionId === curSec);
  const subjects = ofSec.map((r) => r.subject);
  const rec = ofSec.find((r) => r.subject === subject) || ofSec[0];
  const sec = sectionById(curSec);
  const students = getStudents(curSec).filter((s) => s.active);
  const done = Object.values(rec.marks).filter((v): v is number => v != null);
  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center gap-2"><span className="text-[11px] font-bold text-slate-500 mr-1">Exam</span>{names.map((n) => <Chip key={n} active={curExam === n} onClick={() => { setExam(n); setSecId(''); setSubject(''); }}>{n}</Chip>)}</div>
      <div className="flex flex-wrap items-center gap-2"><span className="text-[11px] font-bold text-slate-500 mr-1">Class</span>{secIds.map((id) => <Chip key={id} active={curSec === id} onClick={() => { setSecId(id); setSubject(''); }}>{sectionById(id)?.title}</Chip>)}</div>
      <div className="flex flex-wrap items-center gap-2"><span className="text-[11px] font-bold text-slate-500 mr-1">Subject</span>{subjects.map((s) => <Chip key={s} active={rec.subject === s} onClick={() => setSubject(s)}>{s}</Chip>)}</div>
      <Card title={`${rec.examName}: ${rec.subject}`} right={<span className="text-xs text-slate-500">{sec?.title} · {rec.date} · Max {rec.max} · Pass {rec.passing} · {done.length} of {students.length} entered</span>}>
        <div className="overflow-x-auto">
          <table className="w-full text-xs min-w-[520px]">
            <thead className="text-slate-500 text-left border-b border-[#f0ebe4]"><tr><th className="py-2 pr-3 w-14">Sl No</th><th className="pr-3">Roll No.</th><th className="pr-3">Name</th><th className="pr-3">Marks</th><th>Percentage</th></tr></thead>
            <tbody>
              {students.map((s, i) => { const v = rec.marks[s.id]; return (
                <tr key={s.id} className="border-b border-[#f7f2ec]"><td className="py-2 pr-3 tabular-nums text-slate-500">{i + 1}</td><td className="pr-3 font-mono">{s.roll}</td><td className="pr-3 font-semibold text-slate-800">{s.name}</td>
                  <td className="pr-3 tabular-nums">{v == null ? '-' : `${v} / ${rec.max}`}</td>
                  <td className={`font-bold tabular-nums ${v == null ? 'text-slate-300' : v >= rec.passing ? 'text-emerald-700' : 'text-amber-700'}`}>{v == null ? '-' : `${pctOf(v, rec.max)}%`}</td></tr>); })}
            </tbody>
          </table>
        </div>
        <p className="text-[11px] text-slate-500 mt-3">This tab only shows marks. To add or change marks, use Enter marks.</p>
      </Card>
    </div>
  );
};

export const BoardMarksPage: React.FC = () => {
  const [mode, setMode] = useState<'enter' | 'cycles'>('enter');
  return (
    <div className="space-y-5">
      <div className="flex gap-1.5">
        <Chip active={mode === 'enter'} onClick={() => setMode('enter')}>Enter marks</Chip>
        <Chip active={mode === 'cycles'} onClick={() => setMode('cycles')}>Exam cycles</Chip>
      </div>
      {mode === 'enter' ? <MarksWizard onExit={() => setMode('cycles')} /> : <CyclesView key={mode} onEnter={() => setMode('enter')} />}
    </div>
  );
};
