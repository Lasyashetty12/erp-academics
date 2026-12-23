import React, { useEffect, useMemo, useState } from 'react';
import { Save } from 'lucide-react';
import { apiFetch } from '../services/api';
import { showToast } from '../utils/toast';
import { GroupIcon, PageHead, PickCard, StandardIcon } from '../academic/ui';
import { NumberInput } from '../components/NumberInput';
import { DateInput } from '../components/DateInput';

type ClassRow = { id: number; name: string; standard: string; stream: string; section: string; student_count: number };
type SubjectRow = { id: number; name: string };
type StudentRow = { id: number; full_name: string; roll_number: number };
type ExamRow = { id: number; name: string; exam_type: string; academic_year: string };
type ExamSubjectRow = { id: number; exam: number; subject: number };
type Step = 'class' | 'section' | 'details' | 'entry';
type Details = { examName: string; academicYear: string; date: string; subjectId: number | null; subjectName: string; max: number; passing: number };

const BOARD_TYPE = 'Board';
const field = 'w-full mt-1 bg-slate-50 border border-slate-200 rounded-xl px-3 py-2.5 text-sm outline-none focus:border-indigo-400';
const stdLabel = (s: string) => (s === 'LT' ? 'LT - Long Term' : `${s}th - Standard`);
const classTitle = (c: ClassRow) => (c.standard === 'LT' ? `LT - ${c.stream} - ${c.section}` : `${c.standard}th - ${c.stream} - ${c.section}`);
const pctOf = (v: number, max: number) => Math.round((v / max) * 1000) / 10;
const blankDetails = (): Details => ({
  examName: '', academicYear: '2026-27', date: new Date().toISOString().slice(0, 10), subjectId: null, subjectName: '', max: 100, passing: 35,
});

// Follows ?page= links until every page is read. Works for paginated and plain list responses.
const fetchAll = async <T,>(first: string): Promise<T[]> => {
  const out: T[] = [];
  let path: string | null = first;
  while (path) {
    const res: any = await apiFetch<any>(path);
    out.push(...(res.results ?? res));
    path = res.next ? res.next.split('/api')[1] : null;
  }
  return out;
};

export const BoardMarksPage: React.FC = () => {
  const [step, setStep] = useState<Step>('class');
  const [classes, setClasses] = useState<ClassRow[]>([]);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [standard, setStandard] = useState<string | null>(null);
  const [cls, setCls] = useState<ClassRow | null>(null);
  const [subjects, setSubjects] = useState<SubjectRow[]>([]);
  const [d, setD] = useState<Details>(blankDetails);

  useEffect(() => {
    fetchAll<ClassRow>('/academics/classes')
      .then(setClasses)
      .catch((e: any) => setLoadError(e?.message || 'Could not load classes'));
  }, []);

  const standards = useMemo(() => {
    const map = new Map<string, ClassRow[]>();
    classes.forEach((c) => map.set(c.standard, [...(map.get(c.standard) ?? []), c]));
    return [...map.entries()];
  }, [classes]);

  const crumbs = [
    { label: 'Board marks', onClick: () => setStep('class') },
    ...(standard ? [{ label: stdLabel(standard), onClick: () => setStep('section') }] : []),
    ...(cls ? [{ label: classTitle(cls), onClick: () => setStep('details') }] : []),
  ];

  if (loadError) return <p className="p-4 text-sm text-red-700">{loadError}</p>;

  if (step === 'entry' && cls && d.subjectId) {
    return (
      <MarksEntry
        cls={cls}
        d={d}
        onBack={() => setStep('details')}
        onAnother={() => { setD({ ...d, subjectId: null }); setStep('details'); }}
      />
    );
  }

  if (step === 'class') {
    const total = classes.reduce((a, c) => a + c.student_count, 0);
    return (
      <div className="space-y-5">
        <p className="text-sm text-slate-600">{classes.length} sections · {total} students. Choose a class to enter board exam marks for.</p>
        <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
          {standards.map(([std, rows]) => (
            <PickCard
              key={std}
              icon={<StandardIcon id={std} />}
              title={stdLabel(std)}
              lines={[`${rows.length} Classes`, `${rows.reduce((a, r) => a + r.student_count, 0)} Students`]}
              onClick={() => { setStandard(std); setStep('section'); }}
            />
          ))}
        </div>
      </div>
    );
  }

  if (step === 'section' && standard) {
    const rows = classes.filter((c) => c.standard === standard);
    const students = rows.reduce((a, r) => a + r.student_count, 0);
    return (
      <div className="space-y-5">
        <PageHead title={stdLabel(standard)} sub={`${rows.length} Classes · ${students} Students`} onBack={() => setStep('class')} crumbs={crumbs} />
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-4">
          {rows.map((c) => (
            <PickCard
              key={c.id}
              icon={<GroupIcon kind="section" />}
              title={classTitle(c)}
              lines={[`Total students: ${c.student_count}`]}
              onClick={() => {
                setCls(c);
                setD(blankDetails());
                fetchAll<SubjectRow>(`/academics/subjects?school_class=${c.id}`).then(setSubjects).catch(() => setSubjects([]));
                setStep('details');
              }}
            />
          ))}
        </div>
      </div>
    );
  }

  if (step === 'details' && cls) {
    const start = (e: React.FormEvent) => {
      e.preventDefault();
      if (!d.examName.trim() || !d.subjectId) return;
      if (d.passing > d.max) { showToast('Passing marks cannot be more than the maximum marks.', 'error'); return; }
      setStep('entry');
    };
    return (
      <div className="space-y-5">
        <PageHead title="Exam details" sub={`${classTitle(cls)} · ${cls.student_count} students. Fill these in, then you will see the student list.`} onBack={() => setStep('section')} crumbs={crumbs} />
        <form onSubmit={start} className="bg-white rounded-2xl border border-slate-200 p-5 space-y-4 max-w-2xl">
          <div className="grid sm:grid-cols-2 gap-4">
            <label className="block text-xs font-semibold text-slate-600 sm:col-span-2">Exam name
              <input required value={d.examName} onChange={(e) => setD({ ...d, examName: e.target.value })} placeholder="e.g. Cycle 1 or Preparatory Exam" className={field} />
            </label>
            <label className="block text-xs font-semibold text-slate-600">Exam date
              <DateInput required  value={d.date} onChange={(e) => setD({ ...d, date: e.target.value })} className={field} />
            </label>
            <label className="block text-xs font-semibold text-slate-600">Academic year
              <input value={d.academicYear} onChange={(e) => setD({ ...d, academicYear: e.target.value })} className={field} />
            </label>
            <label className="block text-xs font-semibold text-slate-600 sm:col-span-2">Subject
              <select required value={d.subjectId ?? ''} onChange={(e) => { const id = Number(e.target.value) || null; setD({ ...d, subjectId: id, subjectName: subjects.find((x) => x.id === id)?.name ?? '' }); }} className={field}>
                <option value="">Select subject</option>
                {subjects.map((s) => <option key={s.id} value={s.id}>{s.name}</option>)}
              </select>
            </label>
            <label className="block text-xs font-semibold text-slate-600">Max marks
              <NumberInput required type="number" min={1} value={d.max} onChange={(e) => setD({ ...d, max: Number(e.target.value) })} className={field} />
            </label>
            <label className="block text-xs font-semibold text-slate-600">Passing marks
              <NumberInput required type="number" min={0} value={d.passing} onChange={(e) => setD({ ...d, passing: Number(e.target.value) })} className={field} />
            </label>
          </div>
          <button className="px-5 py-2.5 bg-indigo-600 hover:bg-indigo-700 text-white font-bold rounded-xl text-xs">Show student list</button>
        </form>
      </div>
    );
  }

  return null;
};

const MarksEntry: React.FC<{ cls: ClassRow; d: Details; onBack: () => void; onAnother: () => void }> = ({ cls, d, onBack, onAnother }) => {
  const [students, setStudents] = useState<StudentRow[]>([]);
  const [loading, setLoading] = useState(true);
  const [vals, setVals] = useState<Record<string, string>>({});
  const [saving, setSaving] = useState(false);

  useEffect(() => {
    setLoading(true);
    fetchAll<StudentRow>(`/academics/students?school_class=${cls.id}`)
      .then((rows) => setStudents(rows.sort((a, b) => a.roll_number - b.roll_number)))
      .catch(() => showToast('Could not load students', 'error'))
      .finally(() => setLoading(false));
  }, [cls.id]);

  const num = (s: string | undefined) => (s == null || s.trim() === '' ? null : Number(s));
  const bad = (v: number | null) => v != null && (Number.isNaN(v) || v < 0 || v > d.max);
  const entered = students.map((s) => num(vals[String(s.id)])).filter((v): v is number => v != null && !bad(v));
  const avg = entered.length ? pctOf(entered.reduce((a, b) => a + b, 0) / entered.length, d.max) : null;
  const passed = entered.filter((v) => v >= d.passing).length;

  // One exam per name, type and year; one exam subject per subject under it.
  const ensureExamSubject = async (): Promise<number> => {
    const exams = await fetchAll<ExamRow>('/exams/');
    let exam = exams.find((e) => e.name === d.examName.trim() && e.exam_type === BOARD_TYPE && e.academic_year === d.academicYear);
    if (!exam) {
      exam = await apiFetch<ExamRow>('/exams/', {
        method: 'POST',
        body: JSON.stringify({ name: d.examName.trim(), exam_type: BOARD_TYPE, academic_year: d.academicYear, start_date: d.date, end_date: d.date }),
      });
    }
    const subs = await fetchAll<ExamSubjectRow>('/exams/subjects');
    const existing = subs.find((x) => x.exam === exam!.id && x.subject === d.subjectId);
    if (existing) return existing.id;
    const created = await apiFetch<ExamSubjectRow>('/exams/subjects', {
      method: 'POST',
      body: JSON.stringify({ exam: exam.id, subject: d.subjectId, max_marks: d.max, passing_marks: d.passing, exam_date: d.date }),
    });
    return created.id;
  };

  const save = async () => {
    const wrong = students.find((s) => bad(num(vals[String(s.id)])));
    if (wrong) { showToast(`Marks must be between 0 and ${d.max}. Check ${wrong.full_name}.`, 'error'); return; }
    const marks = students
      .map((s) => ({ student: s.id, marks: num(vals[String(s.id)]), is_absent: false }))
      .filter((m) => m.marks !== null);
    if (!marks.length) { showToast('Enter marks for at least one student first.', 'error'); return; }
    setSaving(true);
    try {
      const esId = await ensureExamSubject();
      await apiFetch(`/exams/subjects/${esId}/marks`, { method: 'PUT', body: JSON.stringify({ marks }) });
      showToast('Marks saved', 'success');
    } catch (err: any) {
      showToast(err?.message || 'Could not save marks', 'error');
    } finally {
      setSaving(false);
    }
  };

  return (
    <div className="space-y-5 max-w-5xl mx-auto">
      <PageHead
        title={`${d.examName}: ${d.subjectName}`}
        sub={`${classTitle(cls)} · ${d.date} · Max ${d.max} · Pass ${d.passing}`}
        onBack={onBack}
        right={
          <>
            <button onClick={onAnother} className="px-4 py-2 border border-slate-200 bg-white text-slate-700 font-bold rounded-xl text-xs hover:bg-slate-50">Enter another subject</button>
            <button onClick={save} disabled={saving} className="flex items-center gap-1.5 px-4 py-2 bg-emerald-600 hover:bg-emerald-700 disabled:opacity-60 text-white font-bold rounded-xl text-xs">
              <Save className="w-3.5 h-3.5" /> {saving ? 'Saving…' : 'Save marks'}
            </button>
          </>
        }
      />
      {entered.length > 0 && (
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
              {loading && <tr><td className="p-6 text-slate-500" colSpan={5}>Loading students…</td></tr>}
              {students.map((s, i) => {
                const raw = vals[String(s.id)];
                const v = num(raw);
                const isBad = bad(v);
                return (
                  <tr key={s.id} className="border-t border-slate-50">
                    <td className="p-3 tabular-nums text-slate-500">{i + 1}</td><td className="p-3 font-mono">{s.roll_number}</td><td className="p-3 font-semibold">{s.full_name}</td>
                    <td className="p-3"><NumberInput type="number" inputMode="decimal" min={0} max={d.max} step="0.5" value={raw ?? ''} aria-label={`Marks for ${s.full_name}`} onChange={(e) => setVals((p) => ({ ...p, [String(s.id)]: e.target.value }))} className={`w-20 bg-slate-50 border rounded-lg px-2 py-1 text-xs outline-none ${isBad ? 'border-rose-400' : 'border-slate-200'}`} /></td>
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
