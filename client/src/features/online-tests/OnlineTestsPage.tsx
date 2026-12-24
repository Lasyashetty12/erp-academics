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

type Mode = 'ONLINE' | 'OFFLINE';
type Status = 'SCHEDULED' | 'LIVE' | 'COMPLETED' | 'CANCELLED';
type Option = 'A' | 'B' | 'C' | 'D';

type TestRow = {
  id: number;
  title: string;
  mode: Mode;
  status: Status;
  class_id: number;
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
  roll_number: number;
  marks_obtained: number | null;
  submitted_at: string | null;
};

type ClassRow = { id: number; name: string };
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
                  <td className="py-2">{r.student_name}</td>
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
  const pickedPapers = (papers ?? []).filter((p) => form.paperIds.includes(p.id));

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

  return (
    <div className="space-y-6">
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
          ) : papers.length === 0 ? (
            <p className="text-sm text-slate-500">
              You have no papers yet. {onOpenPapers && <button type="button" onClick={onOpenPapers} className="font-semibold text-[#a3161b] hover:underline">Open Question Paper Generator</button>}
            </p>
          ) : (
            <ul className="space-y-2">
              {papers.map((p) => {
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
                        <div className="flex flex-wrap gap-2">
                          {classes.map((c) => {
                            const picked = (form.paperClasses[p.id] ?? []).includes(c.id);
                            return (
                              <button
                                key={c.id}
                                type="button"
                                onClick={() => setForm({ ...form, paperClasses: { ...form.paperClasses, [p.id]: toggle(form.paperClasses[p.id] ?? [], c.id) } })}
                                className={`rounded-full border px-3 py-1 text-xs ${picked ? 'border-[#c28535] bg-[#f6efe4] font-semibold text-[#8a5a1f]' : 'border-[#ded9cf] bg-white text-slate-600'}`}
                              >
                                {c.name}
                              </button>
                            );
                          })}
                        </div>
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

      <div className="space-y-3">
        <h2 className="text-lg font-bold text-slate-900">Tests</h2>
        {loading && <p className="text-sm text-slate-500">Loading...</p>}
        {!loading && tests.length === 0 && <p className="text-sm text-slate-500">No tests yet.</p>}
        {tests.map((t) => (
          <button
            key={t.id}
            onClick={() => setSelected(t.id)}
            className={`${cardCls} block w-full text-left transition hover:border-[#c28535]`}
          >
            <div className="flex flex-wrap items-center justify-between gap-2">
              <span className="font-semibold text-slate-900">{t.title}</span>
              <span className="rounded-full bg-[#f6efe4] px-2.5 py-0.5 text-xs font-medium text-[#8a5a1f]">
                {t.status}
              </span>
            </div>
            <p className="mt-1 text-sm text-slate-500">
              {t.class_name}
              {t.subject_name ? ` • ${t.subject_name}` : ''} • {t.mode === 'ONLINE' ? 'Online' : 'Offline'} •{' '}
              {t.scheduled_date}
              {t.start_time ? ` ${t.start_time}` : ''} • {t.question_count ?? 0} questions •{' '}
              {t.submission_count ?? 0} submissions
            </p>
          </button>
        ))}
      </div>
    </div>
  );
}
