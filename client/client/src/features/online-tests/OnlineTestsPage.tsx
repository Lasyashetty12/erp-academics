import { useCallback, useEffect, useState } from 'react';
import type { FormEvent } from 'react';
import { ArrowLeft, FileText, ListChecks, Monitor, Plus, Trophy, X } from 'lucide-react';
import { apiFetch } from '../../services/api';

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

// Same look as the demo ERP's tests screens: indigo actions, slate fields, rounded cards.
const inputCls = 'w-full bg-slate-50 border border-slate-200 rounded-xl px-3 py-2 text-xs outline-none focus:border-indigo-400';
const primaryBtn =
  'px-4 py-2.5 bg-indigo-600 hover:bg-indigo-700 text-white font-bold rounded-xl text-xs transition disabled:opacity-50';
const JSON_HEADERS = { 'Content-Type': 'application/json' };
const STATUSES: Status[] = ['SCHEDULED', 'LIVE', 'COMPLETED', 'CANCELLED'];
const OPTIONS: Option[] = ['A', 'B', 'C', 'D'];

const STATUS_STYLES: Record<string, string> = {
  SCHEDULED: 'bg-slate-100 text-slate-700',
  LIVE: 'bg-emerald-50 text-emerald-700',
  COMPLETED: 'bg-indigo-50 text-indigo-700',
  CANCELLED: 'bg-rose-50 text-rose-700',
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

function SegmentedControl<T extends string>({
  value,
  options,
  onChange,
}: {
  value: T;
  options: { value: T; label: string }[];
  onChange: (v: T) => void;
}) {
  return (
    <div className="flex items-center gap-1.5 bg-slate-100 p-1.5 rounded-2xl text-xs font-bold w-fit">
      {options.map((o) => (
        <button
          key={o.value}
          type="button"
          onClick={() => onChange(o.value)}
          className={`px-3.5 py-1.5 rounded-xl transition ${value === o.value ? 'bg-white shadow-xs text-indigo-700' : 'text-slate-500'}`}
        >
          {o.label}
        </button>
      ))}
    </div>
  );
}

function ModeBadge({ mode }: { mode: Mode }) {
  const online = mode === 'ONLINE';
  return (
    <span
      className={`flex items-center gap-1 px-2 py-0.5 rounded-full text-[10px] font-bold ${
        online ? 'bg-indigo-50 text-indigo-700' : 'bg-amber-50 text-amber-700'
      }`}
    >
      {online ? <Monitor className="w-3 h-3" /> : <FileText className="w-3 h-3" />} {mode}
    </span>
  );
}

function CreateTestModal({
  classes,
  subjects,
  onClose,
  onCreated,
}: {
  classes: ClassRow[];
  subjects: SubjectRow[];
  onClose: () => void;
  onCreated: () => void;
}) {
  const [form, setForm] = useState(EMPTY_TEST);
  const [error, setError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);
  const update = (field: keyof typeof EMPTY_TEST, value: string) => setForm((s) => ({ ...s, [field]: value }));

  // Subjects are stored per class, so only show the ones for the chosen class.
  const classSubjects = subjects.filter(
    (s) => !form.class_id || s.school_class == null || String(s.school_class) === form.class_id,
  );

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    setSaving(true);
    setError(null);
    try {
      await apiFetch('/online-tests/', {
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
      onCreated();
    } catch (x) {
      setError(errorText(x, 'Could not create the test.'));
    } finally {
      setSaving(false);
    }
  };

  return (
    <div className="fixed inset-0 bg-black/40 flex items-center justify-center z-50 p-4">
      <div className="bg-white rounded-2xl w-full max-w-lg shadow-xl">
        <div className="flex items-center justify-between p-5 border-b border-slate-100">
          <h3 className="font-bold text-slate-900">Create Test</h3>
          <button onClick={onClose} aria-label="Close">
            <X className="w-4 h-4 text-slate-500" />
          </button>
        </div>
        <form onSubmit={submit} className="p-5 space-y-3.5">
          {error && (
            <div className="p-2.5 bg-rose-50 border border-rose-200 text-rose-700 rounded-xl text-xs">{error}</div>
          )}
          <SegmentedControl<Mode>
            value={form.mode}
            options={[
              { value: 'ONLINE', label: 'ONLINE' },
              { value: 'OFFLINE', label: 'OFFLINE' },
            ]}
            onChange={(v) => update('mode', v)}
          />
          <input
            required
            value={form.title}
            onChange={(e) => update('title', e.target.value)}
            placeholder="Test title"
            className={inputCls}
          />
          <div className="grid grid-cols-2 gap-3">
            <select required value={form.class_id} onChange={(e) => setForm({ ...form, class_id: e.target.value, subject_id: '' })} className={inputCls}>
              <option value="">Select Class</option>
              {classes.map((c) => (
                <option key={c.id} value={c.id}>
                  {c.name}
                </option>
              ))}
            </select>
            <select value={form.subject_id} onChange={(e) => update('subject_id', e.target.value)} className={inputCls}>
              <option value="">Select Subject (optional)</option>
              {classSubjects.map((s) => (
                <option key={s.id} value={s.id}>
                  {s.name}
                </option>
              ))}
            </select>
          </div>
          <div className="grid grid-cols-3 gap-3">
            <input required type="date" value={form.scheduled_date} onChange={(e) => update('scheduled_date', e.target.value)} className={inputCls} />
            <input type="time" value={form.start_time} onChange={(e) => update('start_time', e.target.value)} className={inputCls} />
            <input type="number" min={1} value={form.duration_minutes} onChange={(e) => update('duration_minutes', e.target.value)} placeholder="Minutes" className={inputCls} />
          </div>
          <input type="number" min={1} value={form.total_marks} onChange={(e) => update('total_marks', e.target.value)} placeholder="Total Marks" className={inputCls} />
          <button disabled={saving} className={`w-full py-3 ${primaryBtn}`}>
            {saving ? 'Creating...' : 'Create Test'}
          </button>
        </form>
      </div>
    </div>
  );
}

function TestDetail({ testId, onBack, onChanged }: { testId: number; onBack: () => void; onChanged: () => void }) {
  const [test, setTest] = useState<TestRow | null>(null);
  const [questions, setQuestions] = useState<QuestionRow[]>([]);
  const [results, setResults] = useState<ResultRow[]>([]);
  const [tab, setTab] = useState<'setup' | 'results'>('setup');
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
      await apiFetch(`/online-tests/${testId}/`, { method: 'PUT', headers: JSON_HEADERS, body: JSON.stringify({ status }) });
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
      <div className="space-y-4 max-w-3xl mx-auto">
        <button onClick={onBack} className="flex items-center gap-2 text-xs font-bold text-slate-500 hover:text-slate-800">
          <ArrowLeft className="w-3.5 h-3.5" /> Back to Tests
        </button>
        {err ? <p className="text-xs text-rose-700">{err}</p> : <div className="text-sm text-slate-500 text-center py-16">Loading...</div>}
      </div>
    );
  }

  return (
    <div className="space-y-5 max-w-3xl mx-auto">
      <button onClick={onBack} className="flex items-center gap-2 text-xs font-bold text-slate-500 hover:text-slate-800">
        <ArrowLeft className="w-3.5 h-3.5" /> Back to Tests
      </button>

      <div className="bg-white rounded-2xl p-5 border border-slate-200 shadow-xs flex flex-col sm:flex-row sm:items-start justify-between gap-3">
        <div>
          <h2 className="text-lg font-bold text-slate-900">{test.title}</h2>
          <p className="text-xs text-slate-500">
            {test.mode} • {test.class_name}
            {test.subject_name ? ` • ${test.subject_name}` : ''} • {test.scheduled_date}
            {test.start_time ? ` ${test.start_time}` : ''} • {test.duration_minutes} min • {test.total_marks} marks
          </p>
        </div>
        <div className="flex items-center gap-2">
          <select value={test.status} onChange={(e) => changeStatus(e.target.value as Status)} className={`${inputCls} w-auto`}>
            {STATUSES.map((s) => (
              <option key={s} value={s}>
                {s}
              </option>
            ))}
          </select>
          <button onClick={removeTest} className="text-[11px] font-bold text-rose-700 hover:underline">
            Delete test
          </button>
        </div>
      </div>

      <SegmentedControl<'setup' | 'results'>
        value={tab}
        options={[
          { value: 'setup', label: 'Setup' },
          { value: 'results', label: 'Results' },
        ]}
        onChange={setTab}
      />

      {err && <p className="text-xs text-rose-700">{err}</p>}

      {tab === 'setup' && test.mode === 'ONLINE' && (
        <div className="bg-white rounded-2xl p-5 border border-slate-200 shadow-xs space-y-4">
          <p className="text-sm font-bold text-slate-800 flex items-center gap-2">
            <ListChecks className="w-4 h-4" /> Question Bank ({questions.length})
          </p>
          <div className="divide-y divide-slate-50">
            {questions.map((item, i) => (
              <div key={item.id} className="py-2.5 text-xs flex items-start justify-between gap-3">
                <div>
                  <p className="font-semibold text-slate-800">
                    {i + 1}. {item.question_text} <span className="text-slate-500">({item.marks} mk)</span>
                  </p>
                  <p className="text-slate-500 mt-1">
                    A) {item.option_a}  B) {item.option_b}  C) {item.option_c}  D) {item.option_d}
                  </p>
                  {item.correct_option && <p className="text-emerald-600 font-bold mt-0.5">Correct: {item.correct_option}</p>}
                </div>
                <button onClick={() => removeQuestion(item.id)} className="text-[11px] font-bold text-rose-700 hover:underline shrink-0">
                  Remove
                </button>
              </div>
            ))}
            {questions.length === 0 && <p className="text-xs text-slate-500 py-4">No questions yet.</p>}
          </div>

          <form onSubmit={addQuestion} className="space-y-2.5 pt-3 border-t border-slate-100">
            <input
              required
              value={q.question_text}
              onChange={(e) => setQ({ ...q, question_text: e.target.value })}
              placeholder="Question text"
              className={inputCls}
            />
            <div className="grid grid-cols-2 gap-2">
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
            <div className="grid grid-cols-2 gap-2">
              <select value={q.correct_option} onChange={(e) => setQ({ ...q, correct_option: e.target.value as Option })} className={inputCls}>
                {OPTIONS.map((o) => (
                  <option key={o} value={o}>
                    Correct: {o}
                  </option>
                ))}
              </select>
              <input type="number" min={0} step="0.5" value={q.marks} onChange={(e) => setQ({ ...q, marks: e.target.value })} placeholder="Marks" className={inputCls} />
            </div>
            <button disabled={busy} className={`w-full py-2.5 ${primaryBtn}`}>
              {busy ? 'Adding...' : 'Add Question'}
            </button>
          </form>
        </div>
      )}

      {tab === 'setup' && test.mode === 'OFFLINE' && (
        <div className="bg-white rounded-2xl p-5 border border-slate-200 shadow-xs text-xs text-slate-500">
          Offline tests are taken on paper. Record marks from the results tab.
        </div>
      )}

      {tab === 'results' && (
        <div className="bg-white rounded-2xl border border-slate-200 shadow-xs overflow-hidden">
          <div className="overflow-x-auto">
            <table className="w-full text-xs">
              <thead className="bg-slate-50 text-slate-500">
                <tr>
                  <th className="text-left p-3">Rank</th>
                  <th className="text-left p-3">Roll No.</th>
                  <th className="text-left p-3">Name</th>
                  <th className="text-left p-3">Marks</th>
                </tr>
              </thead>
              <tbody>
                {results.map((r, i) => (
                  <tr key={r.id} className="border-t border-slate-50">
                    <td className="p-3">{i === 0 && r.marks_obtained !== null ? <Trophy className="w-3.5 h-3.5 text-amber-500" /> : i + 1}</td>
                    <td className="p-3 font-mono">{r.roll_number}</td>
                    <td className="p-3 font-semibold">{r.student_name}</td>
                    <td className="p-3">
                      {r.marks_obtained ?? '—'} / {test.total_marks}
                    </td>
                  </tr>
                ))}
                {results.length === 0 && (
                  <tr>
                    <td colSpan={4} className="p-8 text-center text-slate-500">
                      No submissions yet.
                    </td>
                  </tr>
                )}
              </tbody>
            </table>
          </div>
        </div>
      )}
    </div>
  );
}

export function OnlineTestsPage() {
  const [tests, setTests] = useState<TestRow[]>([]);
  const [classes, setClasses] = useState<ClassRow[]>([]);
  const [subjects, setSubjects] = useState<SubjectRow[]>([]);
  const [loading, setLoading] = useState(true);
  const [err, setErr] = useState<string | null>(null);
  const [modeFilter, setModeFilter] = useState<'' | Mode>('');
  const [showAdd, setShowAdd] = useState(false);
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

  if (selected !== null) {
    return (
      <TestDetail
        testId={selected}
        onBack={() => setSelected(null)}
        onChanged={() => {
          loadTests().catch(() => undefined);
        }}
      />
    );
  }

  const visible = tests.filter((t) => !modeFilter || t.mode === modeFilter);

  return (
    <div className="space-y-5">
      <div className="bg-white rounded-2xl p-4 border border-slate-200 shadow-xs flex flex-col md:flex-row md:items-center justify-between gap-3">
        <SegmentedControl<'' | Mode>
          value={modeFilter}
          options={[
            { value: '', label: 'All' },
            { value: 'ONLINE', label: 'Online' },
            { value: 'OFFLINE', label: 'Offline' },
          ]}
          onChange={setModeFilter}
        />
        <button onClick={() => setShowAdd(true)} className="flex items-center justify-center gap-1.5 px-4 py-2 bg-indigo-600 hover:bg-indigo-700 text-white font-bold rounded-xl text-xs transition">
          <Plus className="w-3.5 h-3.5" /> Create Test
        </button>
      </div>

      {err && <p className="text-xs text-rose-700">{err}</p>}

      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-4">
        {visible.map((t) => (
          <button
            key={t.id}
            onClick={() => setSelected(t.id)}
            className="bg-white rounded-2xl p-5 border border-slate-200 shadow-xs hover:shadow-md transition text-left space-y-3"
          >
            <div className="flex items-center justify-between">
              <ModeBadge mode={t.mode} />
              <span className="text-[10px] text-slate-500">{t.scheduled_date}</span>
            </div>
            <p className="text-sm font-bold text-slate-900">{t.title}</p>
            <p className="text-[11px] text-slate-500">
              {t.class_name}
              {t.subject_name ? ` • ${t.subject_name}` : ''}
            </p>
            <div className="flex items-center justify-between text-[11px] text-slate-500 pt-2 border-t border-slate-100">
              <span>{t.mode === 'ONLINE' ? `${t.question_count ?? 0} questions` : `${t.total_marks} marks`}</span>
              <span className={`px-2 py-0.5 rounded-full font-bold ${STATUS_STYLES[t.status] || ''}`}>{t.status}</span>
            </div>
          </button>
        ))}
        {!loading && visible.length === 0 && (
          <p className="text-sm text-slate-500 col-span-full text-center py-10">No tests scheduled yet.</p>
        )}
        {loading && <p className="text-sm text-slate-500 col-span-full text-center py-10">Loading...</p>}
      </div>

      {showAdd && (
        <CreateTestModal
          classes={classes}
          subjects={subjects}
          onClose={() => setShowAdd(false)}
          onCreated={() => {
            setShowAdd(false);
            loadTests().catch(() => undefined);
          }}
        />
      )}
    </div>
  );
}
