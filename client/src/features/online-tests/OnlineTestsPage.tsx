import { useCallback, useEffect, useState } from 'react';
import type { FormEvent } from 'react';
import { ArrowLeft, Trash2 } from 'lucide-react';
import { apiFetch } from '../../services/api';
import { TestLink } from './TestLink';
import { PaperPicker, downloadPaperPdf, importable } from './PaperPicker';
import '../qpaper/erpConfig';
import { api } from '../qpaper/api/client';
import type { PaperListItem } from '../qpaper/api/types';
import { RichText } from './RichText';
import { DateInput } from '../../components/DateInput';
import { TestAnalysis } from './TestAnalysis';
import { OmrEvaluator, useAnswerKey } from './OfflineOmr';

type Mode = 'ONLINE' | 'OFFLINE';
type Status = 'SCHEDULED' | 'LIVE' | 'COMPLETED' | 'CANCELLED';
type Option = 'A' | 'B' | 'C' | 'D';

type TestRow = {
  id: number;
  title: string;
  mode: Mode;
  status: Status;
  class_id: number;
  class_ids?: number[];
  class_name: string;
  paper_id?: string;
  subject_id: number | null;
  subject_name: string | null;
  scheduled_date: string;
  start_time: string | null;
  duration_minutes: number;
  total_marks: number;
  question_count?: number;
  submission_count?: number;
};

type QuestionRow = {
  id: number;
  question_text: string;
  option_a: string;
  option_b: string;
  option_c: string;
  option_d: string;
  marks: number;
  sort_order: number;
  images?: string[];
  option_images?: string[][];
  chapter?: string;
  concept?: string;
  correct_option?: Option;
};

type ResultRow = {
  id: number;
  student_name: string;
  student_id?: number;
  roll_number: number;
  marks_obtained: number | null;
  submitted_at: string | null;
};

type ClassRow = { id: number; name: string; standard?: string };
type SubjectRow = { id: number; name: string; school_class?: number | null };

const cardCls = 'rounded-2xl border border-[#ded9cf] bg-white p-5 shadow-sm';
const inputCls =
  'w-full rounded-xl border border-[#ded9cf] bg-white px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-[#c28535]/40';
const btnGold =
  'inline-flex items-center gap-2 rounded-xl bg-[#c28535] px-4 py-2 text-sm font-semibold text-white hover:opacity-90 disabled:opacity-50';
const btnGhost =
  'inline-flex items-center gap-2 rounded-xl border border-[#ded9cf] bg-white px-3 py-2 text-sm text-slate-700 hover:bg-[#fdfcfb]';
const JSON_HEADERS = { 'Content-Type': 'application/json' };
const OPTIONS: Option[] = ['A', 'B', 'C', 'D'];

const NEW_FORM = {
  title: '',
  mode: 'ONLINE' as Mode,
  paperIds: [] as string[],
  paperClasses: {} as Record<string, number[]>,
  scheduled_date: '',
  start_time: '',
};
const EMPTY_TEST = {
  title: '',
  mode: 'ONLINE' as Mode,
  class_id: '',
  subject_id: '',
  scheduled_date: '',
  start_time: '',
  duration_minutes: '60',
  total_marks: '100',
};
const EMPTY_Q = {
  question_text: '',
  option_a: '',
  option_b: '',
  option_c: '',
  option_d: '',
  correct_option: 'A' as Option,
  marks: '1',
};

function asList<T>(value: unknown): T[] {
  if (Array.isArray(value)) return value as T[];
  if (value && typeof value === 'object' && Array.isArray((value as { results?: unknown }).results)) {
    return (value as { results: T[] }).results;
  }
  return [];
}

function errorText(e: unknown, fallback = 'Something went wrong.') {
  return e instanceof Error ? e.message : fallback;
}

function TestDetail({
  testId,
  onBack,
  onChanged,
  onOpenPapers,
}: {
  testId: number;
  onBack: () => void;
  onChanged: () => void;
  onOpenPapers?: () => void;
}) {
  const [test, setTest] = useState<TestRow | null>(null);
  const [questions, setQuestions] = useState<QuestionRow[]>([]);
  const [results, setResults] = useState<ResultRow[]>([]);
  const [q, setQ] = useState(EMPTY_Q);
  const [busy, setBusy] = useState(false);
  const [pdfBusy, setPdfBusy] = useState(false);
  const [err, setErr] = useState<string | null>(null);

  const downloadQp = async () => {
    if (!test?.paper_id) return;
    setPdfBusy(true);
    setErr(null);
    try {
      await downloadPaperPdf(test.paper_id, test.title);
    } catch (x) {
      setErr(errorText(x, 'The question paper could not be made.'));
    } finally {
      setPdfBusy(false);
    }
  };

  const load = useCallback(async () => {
    const [d, r] = await Promise.all([
      apiFetch<{ test: TestRow; questions: QuestionRow[] }>(`/online-tests/${testId}/`),
      apiFetch<{ results: ResultRow[] }>(`/online-tests/${testId}/results/`),
    ]);
    setTest(d.test);
    setQuestions(d.questions ?? []);
    setResults(r.results ?? []);
  }, [testId]);

  useEffect(() => {
    load().catch((e) => setErr(errorText(e, 'Could not load this test.')));
  }, [load]);

  const [openStudent, setOpenStudent] = useState<number | null>(null);
  const key = useAnswerKey(testId, test?.mode === 'OFFLINE' ? test.paper_id : undefined, questions.length > 0, load);

  const addQuestion = async (e: FormEvent) => {
    e.preventDefault();
    setBusy(true);
    setErr(null);
    try {
      await apiFetch(`/online-tests/${testId}/questions/`, {
        method: 'POST',
        headers: JSON_HEADERS,
        body: JSON.stringify({ ...q, marks: Number(q.marks) || 1 }),
      });
      setQ(EMPTY_Q);
      await load();
      onChanged();
    } catch (x) {
      setErr(errorText(x));
    } finally {
      setBusy(false);
    }
  };

  const removeQuestion = async (id: number) => {
    if (!window.confirm('Remove this question from the test?')) return;
    try {
      await apiFetch(`/online-tests/questions/${id}/`, { method: 'DELETE' });
      await load();
      onChanged();
    } catch (x) {
      setErr(errorText(x));
    }
  };

  const removeTest = async () => {
    if (!window.confirm('Delete this test, its questions and all submissions?')) return;
    try {
      await apiFetch(`/online-tests/${testId}/`, { method: 'DELETE' });
      onChanged();
      onBack();
    } catch (x) {
      setErr(errorText(x));
    }
  };

  if (openStudent !== null) {
    return <TestAnalysis testId={testId} studentId={openStudent} onBack={() => setOpenStudent(null)} backLabel="Back to test" />;
  }

  if (!test) {
    return (
      <div className="space-y-4">
        <button onClick={onBack} className={btnGhost}>
          <ArrowLeft className="h-4 w-4" /> Back
        </button>
        {err ? <p className="text-sm text-[#a3161b]">{err}</p> : <p className="text-sm text-slate-500">Loading...</p>}
      </div>
    );
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <button onClick={onBack} className={btnGhost}>
          <ArrowLeft className="h-4 w-4" /> All tests
        </button>
        <div className="flex items-center gap-2">
          {test.mode === 'OFFLINE' && test.paper_id && (
            <button onClick={downloadQp} disabled={pdfBusy} className={btnGold}>
              {pdfBusy ? 'Making PDF...' : 'Download question paper'}
            </button>
          )}
          <button onClick={removeTest} className={btnGhost}>
            <Trash2 className="h-4 w-4" /> Delete test
          </button>
        </div>
      </div>

      <div className={cardCls}>
        <h2 className="text-lg font-bold text-slate-900">{test.title}</h2>
        {test.mode === 'ONLINE' && <div className="mt-3"><TestLink id={test.id} title={test.title} /></div>}
        <p className="mt-1 text-sm text-slate-500">
          {test.class_name}
          {test.subject_name ? ` • ${test.subject_name}` : ''} • {test.scheduled_date}
          {test.start_time ? ` at ${test.start_time}` : ''} • {test.duration_minutes} min • {test.total_marks} marks
        </p>
      </div>

      {err && <p className="text-sm text-[#a3161b]">{err}</p>}

      {test.mode === 'OFFLINE' && (
        test.paper_id ? (
          <>
            {key.state === 'loading' && <p className="text-sm text-slate-500">Loading the question paper and its answer key...</p>}
            {key.state === 'error' && (
              <p className="text-sm text-[#a3161b]">{key.msg} <button onClick={() => void key.retry()} className="font-semibold underline">Try again</button></p>
            )}
            {key.state === 'idle' && key.msg && <p className="text-sm text-slate-500">{key.msg}</p>}
            {questions.length > 0 && (
              <>
                <details open className={cardCls}>
                  <summary className="cursor-pointer font-semibold text-slate-900">Question paper and answer key ({questions.length} questions)</summary>
                  <ol className="mt-3 space-y-3">
                    {questions.map((item, i) => (
                      <li key={item.id} className="rounded-xl border border-[#ded9cf] p-3">
                        <RichText className="text-sm font-medium text-slate-900" text={`**${i + 1}.** ${item.question_text}`} images={item.images} />
                        <ul className="mt-2 grid gap-1 text-sm text-slate-700 sm:grid-cols-2">
                          {OPTIONS.map((o) => (
                            <li key={o} className={item.correct_option === o ? 'font-semibold text-[#a3161b]' : ''}>
                              <span className="flex gap-1">{o}. <RichText text={item[`option_${o.toLowerCase()}` as 'option_a']} images={item.option_images?.[OPTIONS.indexOf(o)] || []} /></span>
                            </li>
                          ))}
                        </ul>
                        <p className="mt-1 text-xs text-slate-500">{item.marks} mark(s){item.chapter ? ` · ${item.chapter}${item.concept ? ` · ${item.concept}` : ''}` : ''}</p>
                      </li>
                    ))}
                  </ol>
                </details>
                <OmrEvaluator testId={testId} testTitle={test.title} onGraded={() => { load().catch(() => undefined); onChanged(); }} />
              </>
            )}
          </>
        ) : (
          <p className={`${cardCls} text-sm text-slate-500`}>This test was not made from a question paper, so there is no answer key for the OMR evaluator. Create the test from a question paper to use it.</p>
        )
      )}

      {test.mode === 'ONLINE' && (
        <div className={cardCls}>
          <h3 className="mb-3 font-semibold text-slate-900">Questions ({questions.length})</h3>
          {questions.length === 0 && <p className="text-sm text-slate-500">No questions yet.</p>}
          <ol className="space-y-3">
            {questions.map((item, i) => (
              <li key={item.id} className="rounded-xl border border-[#ded9cf] p-3">
                <div className="flex items-start justify-between gap-3">
                  <RichText className="text-sm font-medium text-slate-900" text={`**${i + 1}.** ${item.question_text}`} images={item.images} />
                  <button onClick={() => removeQuestion(item.id)} className="text-slate-400 hover:text-[#a3161b]" title="Remove">
                    <Trash2 className="h-4 w-4" />
                  </button>
                </div>
                <ul className="mt-2 grid gap-1 text-sm text-slate-700 sm:grid-cols-2">
                  {OPTIONS.map((o) => (
                    <li
                      key={o}
                      className={item.correct_option === o ? 'font-semibold text-[#a3161b]' : ''}
                    >
                      <span className="flex gap-1">{o}. <RichText text={item[`option_${o.toLowerCase()}` as 'option_a']} images={item.option_images?.[OPTIONS.indexOf(o)] || []} /></span>
                    </li>
                  ))}
                </ul>
                <p className="mt-1 text-xs text-slate-500">{item.marks} mark(s){item.chapter ? ` · ${item.chapter}${item.concept ? ` · ${item.concept}` : ''}` : ''}</p>
              </li>
            ))}
          </ol>

          <div className="mt-5">
            <PaperPicker testId={testId} onImported={() => { load().catch(() => undefined); onChanged(); }} onOpenPapers={onOpenPapers} />
          </div>
          <form onSubmit={addQuestion} className="mt-5 space-y-3 border-t border-[#ded9cf] pt-5">
            <h4 className="font-semibold text-slate-900">Add a question</h4>
            <textarea
              required
              rows={2}
              value={q.question_text}
              onChange={(e) => setQ({ ...q, question_text: e.target.value })}
              placeholder="Question text"
              className={inputCls}
            />
            <div className="grid gap-2 sm:grid-cols-2">
              {OPTIONS.map((o) => {
                const key = `option_${o.toLowerCase()}` as 'option_a';
                return (
                  <input
                    key={o}
                    required
                    value={q[key]}
                    onChange={(e) => setQ({ ...q, [key]: e.target.value })}
                    placeholder={`Option ${o}`}
                    className={inputCls}
                  />
                );
              })}
            </div>
            <div className="flex flex-wrap items-center gap-3">
              <label className="text-sm text-slate-700">
                Correct option{' '}
                <select
                  value={q.correct_option}
                  onChange={(e) => setQ({ ...q, correct_option: e.target.value as Option })}
                  className="ml-1 rounded-xl border border-[#ded9cf] bg-white px-2 py-1.5 text-sm"
                >
                  {OPTIONS.map((o) => (
                    <option key={o} value={o}>
                      {o}
                    </option>
                  ))}
                </select>
              </label>
              <label className="text-sm text-slate-700">
                Marks{' '}
                <input
                  type="number"
                  min={0}
                  step="0.5"
                  value={q.marks}
                  onChange={(e) => setQ({ ...q, marks: e.target.value })}
                  className="ml-1 w-24 rounded-xl border border-[#ded9cf] bg-white px-2 py-1.5 text-sm"
                />
              </label>
              <button type="submit" disabled={busy} className={btnGold}>
                Add question
              </button>
            </div>
          </form>
        </div>
      )}

      <div className={cardCls}>
        <h3 className="mb-3 font-semibold text-slate-900">Results ({results.length})</h3>
        {results.length > 0 && questions.length > 0 && <p className="mb-2 text-xs text-slate-500">Click a student to see correct, wrong and skipped questions with subject and concept analysis.</p>}
        {results.length === 0 ? (
          <p className="text-sm text-slate-500">No submissions yet.</p>
        ) : (
          <table className="w-full text-sm">
            <thead className="text-left text-slate-500">
              <tr>
                <th className="py-2">Roll</th>
                <th className="py-2">Student</th>
                <th className="py-2">Marks</th>
                <th className="py-2">Submitted</th>
              </tr>
            </thead>
            <tbody>
              {results.map((r) => (
                <tr key={r.id} className="border-t border-[#ded9cf]">
                  <td className="py-2">{r.roll_number}</td>
                  <td className="py-2">
                    {r.student_id && questions.length > 0 ? (
                      <button onClick={() => setOpenStudent(r.student_id!)} className="font-semibold text-[#a3161b] hover:underline" title="Open the analysis">{r.student_name}</button>
                    ) : r.student_name}
                  </td>
                  <td className="py-2">
                    {r.marks_obtained ?? '—'} / {test.total_marks}
                  </td>
                  <td className="py-2 text-slate-500">
                    {r.submitted_at ? new Date(r.submitted_at).toLocaleString() : '—'}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </div>
    </div>
  );
}

const STD_LABEL: Record<string, string> = { '11': 'Class 11', '12': 'Class 12', LT: 'LT (Long term)' };

/** Pick classes: first the standard (11, 12 or LT), then the sections of it. "Select all" takes the whole standard. */
function ClassChooser({ classes, value, onChange }: { classes: ClassRow[]; value: number[]; onChange: (v: number[]) => void }) {
  const standards = [...new Set(classes.map((c) => c.standard).filter((x): x is string => !!x))].sort();
  const [std, setStd] = useState<string>('All');
  const shown = classes.filter((c) => std === 'All' || c.standard === std);
  const allOn = shown.length > 0 && shown.every((c) => value.includes(c.id));
  const chip = (on: boolean) => `rounded-full border px-3 py-1 text-xs ${on ? 'border-[#c28535] bg-[#f6efe4] font-semibold text-[#8a5a1f]' : 'border-[#ded9cf] bg-white text-slate-600'}`;
  return (
    <div className="space-y-2">
      <div className="flex flex-wrap items-center gap-2">
        {['All', ...standards].map((s) => (
          <button key={s} type="button" onClick={() => setStd(s)} className={`rounded-lg px-3 py-1 text-xs font-semibold ${std === s ? 'bg-[#a3161b] text-white' : 'bg-[#f3efe7] text-slate-600'}`}>
            {s === 'All' ? 'All classes' : STD_LABEL[s] ?? s}
          </button>
        ))}
        <button
          type="button"
          onClick={() => onChange(allOn ? value.filter((id) => !shown.some((c) => c.id === id)) : [...new Set([...value, ...shown.map((c) => c.id)])])}
          className="ml-auto text-xs font-semibold text-[#a3161b] hover:underline"
        >
          {allOn ? 'Clear these' : std === 'All' ? 'Select all' : `Select all of ${STD_LABEL[std] ?? std}`}
        </button>
      </div>
      <div className="flex flex-wrap gap-2">
        {shown.map((c) => {
          const on = value.includes(c.id);
          return (
            <button key={c.id} type="button" onClick={() => onChange(on ? value.filter((id) => id !== c.id) : [...value, c.id])} className={chip(on)}>
              {on ? '✓ ' : ''}{c.name}
            </button>
          );
        })}
      </div>
      {value.length > 0 && <p className="text-[11px] text-slate-500">{value.length} class{value.length === 1 ? '' : 'es'} selected</p>}
    </div>
  );
}

export function OnlineTestsPage({ onOpenPapers }: { onOpenPapers?: () => void } = {}) {
  const [tests, setTests] = useState<TestRow[]>([]);
  const [classes, setClasses] = useState<ClassRow[]>([]);
  const [subjects, setSubjects] = useState<SubjectRow[]>([]);
  const [loading, setLoading] = useState(true);
  const [err, setErr] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [created, setCreated] = useState<{ id: number; title: string }[]>([]);
  const [form, setForm] = useState(NEW_FORM);
  const [papers, setPapers] = useState<PaperListItem[] | null>(null);
  const [saving, setSaving] = useState(false);
  const [pdfBusy, setPdfBusy] = useState<string | null>(null);
  const [view, setView] = useState<'create' | 'conducted'>('create');
  const [q, setQ] = useState('');
  const [fMode, setFMode] = useState<'ALL' | Mode>('ALL');
  const [fStatus, setFStatus] = useState<'ALL' | Status>('ALL');
  const [fStd, setFStd] = useState('All');
  const [selected, setSelected] = useState<number | null>(null);

  const loadTests = useCallback(async () => {
    const data = await apiFetch<{ tests: TestRow[] }>('/online-tests/');
    setTests(data.tests ?? []);
  }, []);

  useEffect(() => {
    let alive = true;
    (async () => {
      try {
        const [t, c, s] = await Promise.all([
          apiFetch<{ tests: TestRow[] }>('/online-tests/'),
          apiFetch<unknown>('/academics/classes?page_size=200&page=1'),
          apiFetch<unknown>('/academics/subjects'),
        ]);
        if (!alive) return;
        setTests(t.tests ?? []);
        setClasses(asList<ClassRow>(c));
        setSubjects(asList<SubjectRow>(s));
      } catch (e) {
        if (alive) setErr(errorText(e, 'Could not load tests.'));
      } finally {
        if (alive) setLoading(false);
      }
    })();
    return () => {
      alive = false;
    };
  }, []);

  useEffect(() => {
    api.papers().then(setPapers).catch(() => setPapers([]));
  }, []);

  const toggle = <T,>(list: T[], v: T) => (list.includes(v) ? list.filter((x) => x !== v) : [...list, v]);
  // Only finished papers (100% of the questions chosen) can be given as a test.
  const readyPapers = (papers ?? []).filter((p) => p.percent >= 100);
  const pickedPapers = readyPapers.filter((p) => form.paperIds.includes(p.id));

  const downloadPaper = async (p: PaperListItem) => {
    setPdfBusy(p.id);
    setErr(null);
    try {
      await downloadPaperPdf(p.id, p.name);
    } catch (x) {
      setErr(errorText(x, 'The question paper could not be made.'));
    } finally {
      setPdfBusy(null);
    }
  };

  const createTest = async (e: FormEvent) => {
    e.preventDefault();
    setErr(null);
    setNotice(null);
    setCreated([]);
    if (!pickedPapers.length) return setErr('Select at least one question paper.');
    const noClass = pickedPapers.find((p) => !(form.paperClasses[p.id] ?? []).length);
    if (noClass) return setErr(`Choose the classes that get "${noClass.name}".`);
    setSaving(true);
    const online = form.mode === 'ONLINE';
    const made: { id: number; title: string }[] = [];
    const left: string[] = [];
    try {
      for (const p of pickedPapers) {
        const paper = await api.paper(p.id);
        const names = paper.structure.subjects.map((sub) => sub.name);
        const fit = online ? (await importable(p.id)).fit : [];
        if (online && !fit.length) {
          left.push(`"${p.name}" has no multiple-choice (A-D) questions`);
          continue;
        }
        const marks = online
          ? fit.reduce((n, q) => n + q.marks, 0)
          : paper.structure.subjects.reduce(
              (n, sub) => n + sub.sections.reduce((m, sec) => m + (sec.marking.full || 1) * (paper.slots[sec.id] ?? []).length, 0), 0);
        const cids = form.paperClasses[p.id] ?? [];
        const subject = names.length === 1
          ? subjects.find((s) => s.name.trim().toLowerCase() === names[0].trim().toLowerCase() && (s.school_class == null || cids.includes(s.school_class)))
          : undefined;
        const title = pickedPapers.length > 1 ? `${form.title.trim()} · ${p.name}` : form.title.trim();
        const t = await apiFetch<{ id: number }>('/online-tests/', {
          method: 'POST',
          headers: JSON_HEADERS,
          body: JSON.stringify({
            title,
            mode: form.mode,
            class_ids: cids,
            paper_id: p.id,
            subject_id: subject?.id ?? null,
            scheduled_date: form.scheduled_date,
            start_time: form.start_time || null,
            duration_minutes: paper.duration_min || 60,
            total_marks: marks || 100,
          }),
        });
        for (const q of fit) {
          await apiFetch(`/online-tests/${t.id}/questions/`, {
            method: 'POST',
            headers: JSON_HEADERS,
            body: JSON.stringify({
              question_text: q.text, option_a: q.options[0], option_b: q.options[1], option_c: q.options[2], option_d: q.options[3],
              correct_option: q.answer, marks: q.marks, images: q.images, option_images: q.optionImages,
              subject_name: q.subject, chapter: q.chapter, concept: q.concept, solution: q.solution, solution_images: q.solutionImages,
            }),
          });
        }
        made.push({ id: t.id, title });
      }
      if (made.length) {
        setForm(NEW_FORM);
        setNotice(
          `${made.length} test${made.length === 1 ? '' : 's'} created.` +
            (online ? ' Share the link so students can sign in and attend on any device.' : ''),
        );
        if (online) setCreated(made);
      }
      if (left.length) setErr(`${left.join('; ')} so no test was made for ${left.length === 1 ? 'it' : 'them'}.`);
      await loadTests();
    } catch (x) {
      setErr(errorText(x, 'Could not create the test.'));
      await loadTests().catch(() => undefined);
    } finally {
      setSaving(false);
    }
  };

  if (selected !== null) {
    return (
      <TestDetail
        testId={selected}
        onOpenPapers={onOpenPapers}
        onBack={() => setSelected(null)}
        onChanged={() => {
          loadTests().catch(() => undefined);
        }}
      />
    );
  }

  const stdOf = new Map(classes.map((c) => [c.id, c.standard ?? '']));
  const standards = [...new Set(classes.map((c) => c.standard).filter((x): x is string => !!x))].sort();
  const needle = q.trim().toLowerCase();
  const filtered = tests.filter((t) =>
    (fMode === 'ALL' || t.mode === fMode) &&
    (fStatus === 'ALL' || t.status === fStatus) &&
    (fStd === 'All' || (t.class_ids ?? [t.class_id]).some((id) => stdOf.get(id) === fStd)) &&
    (!needle || `${t.title} ${t.class_name} ${t.subject_name ?? ''}`.toLowerCase().includes(needle)),
  );
  const pill = (on: boolean) => `rounded-lg px-3 py-1.5 text-xs font-semibold transition ${on ? 'bg-[#a3161b] text-white' : 'bg-[#f3efe7] text-slate-600 hover:bg-[#ebe4d6]'}`;
  const statusTone: Record<string, string> = {
    SCHEDULED: 'bg-sky-50 text-sky-700', LIVE: 'bg-emerald-50 text-emerald-700', COMPLETED: 'bg-[#f6efe4] text-[#8a5a1f]', CANCELLED: 'bg-rose-50 text-rose-700',
  };

  return (
    <div className="space-y-6">
      <div className="flex gap-2 rounded-2xl border border-[#ded9cf] bg-white p-1.5 w-fit">
        <button onClick={() => setView('create')} className={pill(view === 'create')}>Create test</button>
        <button onClick={() => setView('conducted')} className={pill(view === 'conducted')}>
          Conducted tests <span className="opacity-70">({tests.length})</span>
        </button>
      </div>

      {view === 'create' && (
        <>
      <form onSubmit={createTest} className={`${cardCls} grid gap-4 sm:grid-cols-2`}>
        <h2 className="sm:col-span-2 text-lg font-bold text-slate-900">New test</h2>
        <input
          required
          value={form.title}
          onChange={(e) => setForm({ ...form, title: e.target.value })}
          placeholder="Test title"
          className={inputCls}
        />
        <select value={form.mode} onChange={(e) => setForm({ ...form, mode: e.target.value as Mode })} className={inputCls}>
          <option value="ONLINE">Online</option>
          <option value="OFFLINE">Offline</option>
        </select>

        <div className="sm:col-span-2">
          <p className="mb-1.5 text-sm font-semibold text-slate-700">Question papers <span className="font-normal text-slate-500">(tick a paper, then choose the classes that get it)</span></p>
          {papers === null ? (
            <p className="text-sm text-slate-500">Loading your papers...</p>
          ) : readyPapers.length === 0 ? (
            <p className="text-sm text-slate-500">
              {papers.length === 0 ? 'You have no papers yet.' : 'None of your papers is 100% complete yet. Finish choosing the questions of a paper to use it here.'} {onOpenPapers && <button type="button" onClick={onOpenPapers} className="font-semibold text-[#a3161b] hover:underline">Open Question Paper Generator</button>}
            </p>
          ) : (
            <ul className="space-y-2">
              {readyPapers.map((p) => {
                const on = form.paperIds.includes(p.id);
                return (
                  <li key={p.id} className={`rounded-xl border px-3 py-2 ${on ? 'border-[#c28535] bg-[#fdf8ef]' : 'border-[#ded9cf] bg-white'}`}>
                    <div className="flex flex-wrap items-center justify-between gap-3">
                      <label className="flex flex-1 cursor-pointer items-center gap-3">
                        <input type="checkbox" checked={on} onChange={() => setForm({ ...form, paperIds: toggle(form.paperIds, p.id) })} className="h-4 w-4 accent-[#c28535]" />
                        <span>
                          <span className="block text-sm font-semibold text-slate-900">{p.name}</span>
                          <span className="block text-xs text-slate-500">{p.exam_label} • {p.question_count} questions • {p.duration_min ?? 60} min</span>
                        </span>
                      </label>
                      {on && form.mode === 'OFFLINE' && (
                        <button type="button" disabled={pdfBusy !== null} onClick={() => downloadPaper(p)} className={btnGhost}>
                          {pdfBusy === p.id ? 'Making PDF...' : 'Download question paper'}
                        </button>
                      )}
                    </div>
                    {on && (
                      <div className="mt-2 border-t border-[#ece6d9] pt-2">
                        <p className="mb-1.5 text-xs font-semibold text-slate-600">Classes for this paper</p>
                        <ClassChooser
                          classes={classes}
                          value={form.paperClasses[p.id] ?? []}
                          onChange={(v) => setForm({ ...form, paperClasses: { ...form.paperClasses, [p.id]: v } })}
                        />
                      </div>
                    )}
                  </li>
                );
              })}
            </ul>
          )}
          {pickedPapers.length > 0 && (
            <p className="mt-2 text-xs text-slate-500">
              Subject, duration and marks come from the selected paper{pickedPapers.length === 1 ? '' : 's'}.
              {form.mode === 'OFFLINE' ? ' The test is added right away; no student link is needed.' : ''}
            </p>
          )}
        </div>

        <DateInput required value={form.scheduled_date} onChange={(e) => setForm({ ...form, scheduled_date: e.target.value })} className={inputCls} />
        <input type="time" value={form.start_time} onChange={(e) => setForm({ ...form, start_time: e.target.value })} className={inputCls} />

        <div className="sm:col-span-2 flex flex-wrap items-center gap-3">
          <button type="submit" disabled={saving} className={btnGold}>
            {saving ? 'Creating...' : form.mode === 'OFFLINE' ? 'Add test' : 'Create test'}
          </button>
          {notice && <span className="text-sm text-slate-600">{notice}</span>}
          {err && <span className="text-sm text-[#a3161b]">{err}</span>}
        </div>
      </form>
      {created.map((c) => (
        <TestLink key={c.id} id={c.id} title={c.title} />
      ))}

          {created.length > 0 && (
            <button onClick={() => setView('conducted')} className="text-sm font-semibold text-[#a3161b] hover:underline">
              See it in Conducted tests →
            </button>
          )}
        </>
      )}

      {view === 'conducted' && (
        <div className="space-y-4">
          <div className={`${cardCls} space-y-3`}>
            <input value={q} onChange={(e) => setQ(e.target.value)} placeholder="Search by test name, class or subject" className={inputCls} />
            <div className="flex flex-wrap items-center gap-x-5 gap-y-2">
              <div className="flex flex-wrap gap-1.5">
                {(['ALL', 'ONLINE', 'OFFLINE'] as const).map((m) => <button key={m} onClick={() => setFMode(m)} className={pill(fMode === m)}>{m === 'ALL' ? 'Online + offline' : m === 'ONLINE' ? 'Online' : 'Offline'}</button>)}
              </div>
              <div className="flex flex-wrap gap-1.5">
                {(['ALL', 'SCHEDULED', 'LIVE', 'COMPLETED'] as const).map((st) => <button key={st} onClick={() => setFStatus(st)} className={pill(fStatus === st)}>{st === 'ALL' ? 'Any status' : st === 'SCHEDULED' ? 'Upcoming' : st === 'LIVE' ? 'Live now' : 'Completed'}</button>)}
              </div>
              <div className="flex flex-wrap gap-1.5">
                {['All', ...standards].map((s) => <button key={s} onClick={() => setFStd(s)} className={pill(fStd === s)}>{s === 'All' ? 'All classes' : STD_LABEL[s] ?? s}</button>)}
              </div>
            </div>
            <p className="text-xs text-slate-500">{filtered.length} of {tests.length} test{tests.length === 1 ? '' : 's'}, newest first. Click a test to see its results, questions and link.</p>
          </div>
          {loading && <p className="text-sm text-slate-500">Loading...</p>}
          {!loading && tests.length === 0 && <p className="text-sm text-slate-500">No tests yet. Make one in the Create test tab.</p>}
          {!loading && tests.length > 0 && filtered.length === 0 && <p className="text-sm text-slate-500">No test matches these filters.</p>}
          <div className="grid gap-3 lg:grid-cols-2">
            {filtered.map((t) => (
              <button key={t.id} onClick={() => setSelected(t.id)} className={`${cardCls} block w-full text-left transition hover:border-[#c28535]`}>
                <div className="flex items-start justify-between gap-2">
                  <span className="font-semibold text-slate-900">{t.title}</span>
                  <span className={`shrink-0 rounded-full px-2.5 py-0.5 text-[11px] font-semibold ${statusTone[t.status] ?? 'bg-slate-100 text-slate-600'}`}>{t.status === 'SCHEDULED' ? 'UPCOMING' : t.status}</span>
                </div>
                <div className="mt-2 flex flex-wrap gap-1.5">
                  <span className="rounded-full bg-[#a3161b] px-2 py-0.5 text-[10px] font-bold text-white">{t.mode === 'ONLINE' ? 'ONLINE' : 'OFFLINE'}</span>
                  {t.class_name.split(', ').map((n) => <span key={n} className="rounded-full bg-[#f3efe7] px-2 py-0.5 text-[10px] font-semibold text-slate-600">{n}</span>)}
                  {t.subject_name && <span className="rounded-full bg-sky-50 px-2 py-0.5 text-[10px] font-semibold text-sky-700">{t.subject_name}</span>}
                </div>
                <p className="mt-2 text-xs text-slate-500">
                  {t.scheduled_date}{t.start_time ? ` · ${t.start_time}` : ''} · {t.duration_minutes} min · {t.total_marks} marks
                </p>
                <p className="mt-1 text-xs text-slate-500">
                  {t.mode === 'ONLINE' ? `${t.question_count ?? 0} questions · ` : ''}{t.submission_count ?? 0} {t.mode === 'ONLINE' ? 'submitted' : 'marks entered'}
                </p>
              </button>
            ))}
          </div>
        </div>
      )}
    </div>
  );
}
