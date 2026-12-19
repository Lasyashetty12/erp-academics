import { useCallback, useEffect, useState } from 'react';
import type { FormEvent } from 'react';
import { ArrowLeft, Trash2 } from 'lucide-react';
import { apiFetch } from '../../services/api';
import { TestLink } from './TestLink';
import { PaperPicker } from './PaperPicker';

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
const STATUSES: Status[] = ['SCHEDULED', 'LIVE', 'COMPLETED', 'CANCELLED'];
const OPTIONS: Option[] = ['A', 'B', 'C', 'D'];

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
  const [err, setErr] = useState<string | null>(null);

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

  const changeStatus = async (status: Status) => {
    try {
      await apiFetch(`/online-tests/${testId}/`, {
        method: 'PUT',
        headers: JSON_HEADERS,
        body: JSON.stringify({ status }),
      });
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
          <select
            value={test.status}
            onChange={(e) => changeStatus(e.target.value as Status)}
            className="rounded-xl border border-[#ded9cf] bg-white px-3 py-2 text-sm"
          >
            {STATUSES.map((s) => (
              <option key={s} value={s}>
                {s}
              </option>
            ))}
          </select>
          <button onClick={removeTest} className={btnGhost}>
            <Trash2 className="h-4 w-4" /> Delete test
          </button>
        </div>
      </div>

      <div className={cardCls}>
        <h2 className="text-lg font-bold text-slate-900">{test.title}</h2>
        <div className="mt-3"><TestLink id={test.id} title={test.title} /></div>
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
                  <p className="text-sm font-medium text-slate-900">
                    {i + 1}. {item.question_text}
                  </p>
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
                      {o}. {item[`option_${o.toLowerCase()}` as 'option_a']}
                    </li>
                  ))}
                </ul>
                <p className="mt-1 text-xs text-slate-500">{item.marks} mark(s)</p>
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
  const [createdId, setCreatedId] = useState<number | null>(null);
  const [createdTitle, setCreatedTitle] = useState('');
  const [form, setForm] = useState(EMPTY_TEST);
  const [saving, setSaving] = useState(false);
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

  // Subjects are stored per class, so show only the ones for the chosen class.
  const classSubjects = subjects.filter(
    (s) => !form.class_id || s.school_class == null || String(s.school_class) === form.class_id,
  );

  const createTest = async (e: FormEvent) => {
    e.preventDefault();
    setSaving(true);
    setErr(null);
    setNotice(null);
    setCreatedId(null);
    try {
      const made = await apiFetch<{ id: number }>('/online-tests/', {
        method: 'POST',
        headers: JSON_HEADERS,
        body: JSON.stringify({
          title: form.title.trim(),
          mode: form.mode,
          class_id: Number(form.class_id),
          subject_id: form.subject_id ? Number(form.subject_id) : null,
          scheduled_date: form.scheduled_date,
          start_time: form.start_time || null,
          duration_minutes: Number(form.duration_minutes) || 60,
          total_marks: Number(form.total_marks) || 100,
        }),
      });
      setCreatedTitle(form.title.trim());
      setForm(EMPTY_TEST);
      setNotice('Test created. Share this link so students can sign in and attend it on any device.');
      setCreatedId(made?.id ?? null);
      await loadTests();
    } catch (x) {
      setErr(errorText(x, 'Could not create the test.'));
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
      <form onSubmit={createTest} className={`${cardCls} grid gap-3 sm:grid-cols-2 lg:grid-cols-4`}>
        <h2 className="sm:col-span-2 lg:col-span-4 text-lg font-bold text-slate-900">New test</h2>
        <input
          required
          value={form.title}
          onChange={(e) => setForm({ ...form, title: e.target.value })}
          placeholder="Test title"
          className={`${inputCls} lg:col-span-2`}
        />
        <select
          value={form.mode}
          onChange={(e) => setForm({ ...form, mode: e.target.value as Mode })}
          className={inputCls}
        >
          <option value="ONLINE">Online</option>
          <option value="OFFLINE">Offline</option>
        </select>
        <select
          required
          value={form.class_id}
          onChange={(e) => setForm({ ...form, class_id: e.target.value, subject_id: '' })}
          className={inputCls}
        >
          <option value="">Select class</option>
          {classes.map((c) => (
            <option key={c.id} value={c.id}>
              {c.name}
            </option>
          ))}
        </select>
        <select
          value={form.subject_id}
          onChange={(e) => setForm({ ...form, subject_id: e.target.value })}
          className={inputCls}
        >
          <option value="">No subject</option>
          {classSubjects.map((s) => (
            <option key={s.id} value={s.id}>
              {s.name}
            </option>
          ))}
        </select>
        <input
          required
          type="date"
          value={form.scheduled_date}
          onChange={(e) => setForm({ ...form, scheduled_date: e.target.value })}
          className={inputCls}
        />
        <input
          type="time"
          value={form.start_time}
          onChange={(e) => setForm({ ...form, start_time: e.target.value })}
          className={inputCls}
        />
        <input
          type="number"
          min={1}
          value={form.duration_minutes}
          onChange={(e) => setForm({ ...form, duration_minutes: e.target.value })}
          placeholder="Minutes"
          className={inputCls}
        />
        <input
          type="number"
          min={1}
          value={form.total_marks}
          onChange={(e) => setForm({ ...form, total_marks: e.target.value })}
          placeholder="Total marks"
          className={inputCls}
        />
        <div className="sm:col-span-2 lg:col-span-4 flex items-center gap-3">
          <button type="submit" disabled={saving} className={btnGold}>
            {saving ? 'Saving...' : 'Create test'}
          </button>
          {notice && <span className="text-sm text-slate-600">{notice}</span>}
          {err && <span className="text-sm text-[#a3161b]">{err}</span>}
        </div>
      </form>

      {createdId !== null && <TestLink id={createdId} title={createdTitle} />}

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
