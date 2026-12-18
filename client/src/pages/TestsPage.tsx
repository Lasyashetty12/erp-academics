import React, { useCallback, useEffect, useState } from 'react';
import { apiFetch } from '../services/api';
import { useAuth } from '../context/AuthContext';
import { ArrowLeft, FileText, ListChecks, Monitor, Plus, Trophy, Upload, X } from 'lucide-react';

// Staff side of the tests module. Uses the existing demo API:
//   GET/POST /tests, GET/PUT/DELETE /tests/:id, POST /tests/:id/questions,
//   PUT/DELETE /tests/questions/:id, POST /tests/:id/upload-paper, GET /tests/:id/results,
//   GET /branches/:branchId/meta.

type Mode = 'ONLINE' | 'OFFLINE';
type Status = 'SCHEDULED' | 'LIVE' | 'COMPLETED' | 'CANCELLED';
type Option = 'A' | 'B' | 'C' | 'D';

interface TestRow {
  id: string;
  title: string;
  mode: Mode;
  status: Status;
  class_id: string;
  class_name: string;
  batch_id: string;
  batch_name: string;
  subject_id: string | null;
  subject_name: string | null;
  scheduled_date: string;
  start_time: string | null;
  duration_minutes: number;
  total_marks: number;
  question_paper_url: string | null;
  questionCount?: number;
  submissionCount?: number;
}
interface QuestionRow {
  id: string;
  question_text: string;
  option_a: string;
  option_b: string;
  option_c: string;
  option_d: string;
  marks: number;
  sort_order: number;
  correct_option?: Option;
}
interface ResultRow {
  id: string;
  register_number: string;
  student_name: string;
  marks_obtained: number | null;
}
interface Meta {
  classes: { id: string; name: string }[];
  batches: { id: string; name: string }[];
  subjects: { id: string; name: string }[];
}

const STATUSES: Status[] = ['SCHEDULED', 'LIVE', 'COMPLETED', 'CANCELLED'];
const OPTIONS: Option[] = ['A', 'B', 'C', 'D'];
const STATUS_STYLES: Record<string, string> = {
  SCHEDULED: 'bg-slate-100 text-slate-700',
  LIVE: 'bg-emerald-50 text-emerald-700',
  COMPLETED: 'bg-indigo-50 text-indigo-700',
  CANCELLED: 'bg-rose-50 text-rose-700',
};
const inputCls = 'w-full bg-slate-50 border border-slate-200 rounded-xl px-3 py-2 text-xs outline-none focus:border-indigo-400';
const primaryBtn = 'px-4 py-2.5 bg-indigo-600 hover:bg-indigo-700 text-white font-bold rounded-xl text-xs transition disabled:opacity-50';
const JSON_HEADERS = { 'Content-Type': 'application/json' };
const EMPTY_TEST = { title: '', mode: 'ONLINE' as Mode, class_id: '', batch_id: '', subject_id: '', scheduled_date: '', start_time: '', duration_minutes: '60', total_marks: '100' };
const EMPTY_Q = { question_text: '', option_a: '', option_b: '', option_c: '', option_d: '', correct_option: 'A' as Option, marks: '1' };

function errorText(e: unknown, fallback = 'Something went wrong.') {
  return e instanceof Error ? e.message : fallback;
}

function Segmented<T extends string>({ value, options, onChange }: { value: T; options: { value: T; label: string }[]; onChange: (v: T) => void }) {
  return (
    <div className="flex items-center gap-1.5 bg-slate-100 p-1.5 rounded-2xl text-xs font-bold w-fit">
      {options.map((o) => (
        <button key={o.value} type="button" onClick={() => onChange(o.value)} className={`px-3.5 py-1.5 rounded-xl transition ${value === o.value ? 'bg-white shadow-xs text-indigo-700' : 'text-slate-500'}`}>
          {o.label}
        </button>
      ))}
    </div>
  );
}

function CreateTestModal({ branchId, meta, onClose, onCreated }: { branchId: string; meta: Meta; onClose: () => void; onCreated: () => void }) {
  const [form, setForm] = useState(EMPTY_TEST);
  const [error, setError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);
  const set = (k: keyof typeof EMPTY_TEST, v: string) => setForm((s) => ({ ...s, [k]: v }));

  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    setSaving(true);
    setError(null);
    try {
      await apiFetch('/tests', {
        method: 'POST',
        headers: JSON_HEADERS,
        body: JSON.stringify({
          branch_id: branchId,
          title: form.title.trim(),
          mode: form.mode,
          class_id: form.class_id,
          batch_id: form.batch_id,
          subject_id: form.subject_id || null,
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
          <button onClick={onClose} aria-label="Close"><X className="w-4 h-4 text-slate-500" /></button>
        </div>
        <form onSubmit={submit} className="p-5 space-y-3.5">
          {error && <div className="p-2.5 bg-rose-50 border border-rose-200 text-rose-700 rounded-xl text-xs">{error}</div>}
          <Segmented<Mode> value={form.mode} options={[{ value: 'ONLINE', label: 'ONLINE' }, { value: 'OFFLINE', label: 'OFFLINE' }]} onChange={(v) => set('mode', v)} />
          <input required value={form.title} onChange={(e) => set('title', e.target.value)} placeholder="Test title" className={inputCls} />
          <div className="grid grid-cols-2 gap-3">
            <select required value={form.class_id} onChange={(e) => set('class_id', e.target.value)} className={inputCls}>
              <option value="">Select Class</option>
              {meta.classes.map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}
            </select>
            <select required value={form.batch_id} onChange={(e) => set('batch_id', e.target.value)} className={inputCls}>
              <option value="">Select Batch</option>
              {meta.batches.map((b) => <option key={b.id} value={b.id}>{b.name}</option>)}
            </select>
          </div>
          <select value={form.subject_id} onChange={(e) => set('subject_id', e.target.value)} className={inputCls}>
            <option value="">Select Subject (optional)</option>
            {meta.subjects.map((s) => <option key={s.id} value={s.id}>{s.name}</option>)}
          </select>
          <div className="grid grid-cols-3 gap-3">
            <input required type="date" value={form.scheduled_date} onChange={(e) => set('scheduled_date', e.target.value)} className={inputCls} />
            <input type="time" value={form.start_time} onChange={(e) => set('start_time', e.target.value)} className={inputCls} />
            <input type="number" min={1} value={form.duration_minutes} onChange={(e) => set('duration_minutes', e.target.value)} placeholder="Minutes" className={inputCls} />
          </div>
          <input type="number" min={1} value={form.total_marks} onChange={(e) => set('total_marks', e.target.value)} placeholder="Total Marks" className={inputCls} />
          <button disabled={saving} className={`w-full py-3 ${primaryBtn}`}>{saving ? 'Creating...' : 'Create Test'}</button>
        </form>
      </div>
    </div>
  );
}

function TestDetail({ testId, onBack, onChanged }: { testId: string; onBack: () => void; onChanged: () => void }) {
  const [test, setTest] = useState<TestRow | null>(null);
  const [questions, setQuestions] = useState<QuestionRow[]>([]);
  const [results, setResults] = useState<ResultRow[]>([]);
  const [tab, setTab] = useState<'setup' | 'results'>('setup');
  const [q, setQ] = useState(EMPTY_Q);
  const [busy, setBusy] = useState(false);
  const [uploading, setUploading] = useState(false);
  const [err, setErr] = useState<string | null>(null);

  const load = useCallback(async () => {
    const [d, r] = await Promise.all([
      apiFetch<{ test: TestRow; questions: QuestionRow[] }>(`/tests/${testId}`),
      apiFetch<{ results: ResultRow[] }>(`/tests/${testId}/results`),
    ]);
    setTest(d.test);
    setQuestions(d.questions ?? []);
    setResults(r.results ?? []);
  }, [testId]);

  useEffect(() => {
    load().catch((e) => setErr(errorText(e, 'Could not load this test.')));
  }, [load]);

  const addQuestion = async (e: React.FormEvent) => {
    e.preventDefault();
    setBusy(true);
    setErr(null);
    try {
      await apiFetch(`/tests/${testId}/questions`, { method: 'POST', headers: JSON_HEADERS, body: JSON.stringify({ ...q, marks: Number(q.marks) || 1 }) });
      setQ(EMPTY_Q);
      await load();
      onChanged();
    } catch (x) {
      setErr(errorText(x));
    } finally {
      setBusy(false);
    }
  };

  const removeQuestion = async (id: string) => {
    if (!window.confirm('Remove this question from the test?')) return;
    try {
      await apiFetch(`/tests/questions/${id}`, { method: 'DELETE' });
      await load();
      onChanged();
    } catch (x) {
      setErr(errorText(x));
    }
  };

  const changeStatus = async (status: Status) => {
    try {
      await apiFetch(`/tests/${testId}`, { method: 'PUT', headers: JSON_HEADERS, body: JSON.stringify({ status }) });
      await load();
      onChanged();
    } catch (x) {
      setErr(errorText(x));
    }
  };

  const removeTest = async () => {
    if (!window.confirm('Delete this test, its questions and all submissions?')) return;
    try {
      await apiFetch(`/tests/${testId}`, { method: 'DELETE' });
      onChanged();
      onBack();
    } catch (x) {
      setErr(errorText(x));
    }
  };

  const uploadPaper = async (file: File) => {
    setUploading(true);
    setErr(null);
    try {
      const fd = new FormData();
      fd.append('paper', file);
      await apiFetch(`/tests/${testId}/upload-paper`, { method: 'POST', body: fd });
      await load();
    } catch (x) {
      setErr(errorText(x, 'Could not upload the paper.'));
    } finally {
      setUploading(false);
    }
  };

  if (!test) {
    return (
      <div className="space-y-4 max-w-3xl mx-auto">
        <button onClick={onBack} className="flex items-center gap-2 text-xs font-bold text-slate-500 hover:text-slate-800"><ArrowLeft className="w-3.5 h-3.5" /> Back to Tests</button>
        {err ? <p className="text-xs text-rose-700">{err}</p> : <div className="text-sm text-slate-500 text-center py-16">Loading...</div>}
      </div>
    );
  }

  return (
    <div className="space-y-5 max-w-3xl mx-auto">
      <button onClick={onBack} className="flex items-center gap-2 text-xs font-bold text-slate-500 hover:text-slate-800"><ArrowLeft className="w-3.5 h-3.5" /> Back to Tests</button>

      <div className="bg-white rounded-2xl p-5 border border-slate-200 shadow-xs flex flex-col sm:flex-row sm:items-start justify-between gap-3">
        <div>
          <h2 className="text-lg font-bold text-slate-900">{test.title}</h2>
          <p className="text-xs text-slate-500">
            {test.mode} • {test.class_name} • {test.batch_name}
            {test.subject_name ? ` • ${test.subject_name}` : ''} • {test.scheduled_date}
            {test.start_time ? ` ${test.start_time}` : ''} • {test.duration_minutes} min • {test.total_marks} marks
          </p>
        </div>
        <div className="flex items-center gap-2">
          <select value={test.status} onChange={(e) => changeStatus(e.target.value as Status)} className={`${inputCls} w-auto`}>
            {STATUSES.map((s) => <option key={s} value={s}>{s}</option>)}
          </select>
          <button onClick={removeTest} className="text-[11px] font-bold text-rose-700 hover:underline">Delete test</button>
        </div>
      </div>

      <Segmented<'setup' | 'results'> value={tab} options={[{ value: 'setup', label: 'Setup' }, { value: 'results', label: 'Results' }]} onChange={setTab} />
      {err && <p className="text-xs text-rose-700">{err}</p>}

      {tab === 'setup' && test.mode === 'OFFLINE' && (
        <div className="bg-white rounded-2xl p-5 border border-slate-200 shadow-xs space-y-3">
          <p className="text-sm font-bold text-slate-800 flex items-center gap-2"><FileText className="w-4 h-4" /> Question Paper</p>
          {test.question_paper_url ? (
            <a href={test.question_paper_url} target="_blank" rel="noreferrer" className="text-indigo-600 text-xs font-semibold underline">View uploaded paper</a>
          ) : <p className="text-xs text-slate-500">No question paper uploaded yet.</p>}
          <label className="inline-flex items-center gap-1.5 px-4 py-2 bg-indigo-50 hover:bg-indigo-100 text-indigo-700 font-bold rounded-xl text-xs cursor-pointer">
            <Upload className="w-3.5 h-3.5" /> {uploading ? 'Uploading...' : 'Upload Paper'}
            <input type="file" className="hidden" disabled={uploading} onChange={(e) => e.target.files?.[0] && uploadPaper(e.target.files[0])} />
          </label>
        </div>
      )}

      {tab === 'setup' && test.mode === 'ONLINE' && (
        <div className="bg-white rounded-2xl p-5 border border-slate-200 shadow-xs space-y-4">
          <p className="text-sm font-bold text-slate-800 flex items-center gap-2"><ListChecks className="w-4 h-4" /> Question Bank ({questions.length})</p>
          <div className="divide-y divide-slate-50">
            {questions.map((item, i) => (
              <div key={item.id} className="py-2.5 text-xs flex items-start justify-between gap-3">
                <div>
                  <p className="font-semibold text-slate-800">{i + 1}. {item.question_text} <span className="text-slate-500">({item.marks} mk)</span></p>
                  <p className="text-slate-500 mt-1">A) {item.option_a}  B) {item.option_b}  C) {item.option_c}  D) {item.option_d}</p>
                  {item.correct_option && <p className="text-emerald-600 font-bold mt-0.5">Correct: {item.correct_option}</p>}
                </div>
                <button onClick={() => removeQuestion(item.id)} className="text-[11px] font-bold text-rose-700 hover:underline shrink-0">Remove</button>
              </div>
            ))}
            {questions.length === 0 && <p className="text-xs text-slate-500 py-4">No questions yet.</p>}
          </div>
          <form onSubmit={addQuestion} className="space-y-2.5 pt-3 border-t border-slate-100">
            <input required value={q.question_text} onChange={(e) => setQ({ ...q, question_text: e.target.value })} placeholder="Question text" className={inputCls} />
            <div className="grid grid-cols-2 gap-2">
              {OPTIONS.map((o) => {
                const key = `option_${o.toLowerCase()}` as 'option_a';
                return <input key={o} required value={q[key]} onChange={(e) => setQ({ ...q, [key]: e.target.value })} placeholder={`Option ${o}`} className={inputCls} />;
              })}
            </div>
            <div className="grid grid-cols-2 gap-2">
              <select value={q.correct_option} onChange={(e) => setQ({ ...q, correct_option: e.target.value as Option })} className={inputCls}>
                {OPTIONS.map((o) => <option key={o} value={o}>Correct: {o}</option>)}
              </select>
              <input type="number" min={0} step="0.5" value={q.marks} onChange={(e) => setQ({ ...q, marks: e.target.value })} placeholder="Marks" className={inputCls} />
            </div>
            <button disabled={busy} className={`w-full py-2.5 ${primaryBtn}`}>{busy ? 'Adding...' : 'Add Question'}</button>
          </form>
        </div>
      )}

      {tab === 'results' && (
        <div className="bg-white rounded-2xl border border-slate-200 shadow-xs overflow-hidden">
          <div className="overflow-x-auto">
            <table className="w-full text-xs">
              <thead className="bg-slate-50 text-slate-500">
                <tr><th className="text-left p-3">Rank</th><th className="text-left p-3">Register No.</th><th className="text-left p-3">Name</th><th className="text-left p-3">Marks</th></tr>
              </thead>
              <tbody>
                {results.map((r, i) => (
                  <tr key={r.id} className="border-t border-slate-50">
                    <td className="p-3">{i === 0 && r.marks_obtained !== null ? <Trophy className="w-3.5 h-3.5 text-amber-500" /> : i + 1}</td>
                    <td className="p-3 font-mono">{r.register_number}</td>
                    <td className="p-3 font-semibold">{r.student_name}</td>
                    <td className="p-3">{r.marks_obtained ?? '—'} / {test.total_marks}</td>
                  </tr>
                ))}
                {results.length === 0 && <tr><td colSpan={4} className="p-8 text-center text-slate-500">No submissions yet.</td></tr>}
              </tbody>
            </table>
          </div>
        </div>
      )}
    </div>
  );
}

export const TestsPage: React.FC = () => {
  const { currentBranch } = useAuth();
  const branchId = currentBranch?.id || '';
  const [tests, setTests] = useState<TestRow[]>([]);
  const [meta, setMeta] = useState<Meta>({ classes: [], batches: [], subjects: [] });
  const [modeFilter, setModeFilter] = useState<'' | Mode>('');
  const [showAdd, setShowAdd] = useState(false);
  const [selected, setSelected] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [err, setErr] = useState<string | null>(null);

  const load = useCallback(async () => {
    if (!branchId) return;
    const qs = new URLSearchParams({ branch_id: branchId, ...(modeFilter ? { mode: modeFilter } : {}) });
    const res = await apiFetch<{ tests: TestRow[] }>(`/tests?${qs.toString()}`);
    setTests(res.tests || []);
  }, [branchId, modeFilter]);

  useEffect(() => {
    if (!branchId) return;
    apiFetch<Meta>(`/branches/${branchId}/meta`).then(setMeta).catch(() => undefined);
  }, [branchId]);

  useEffect(() => {
    setLoading(true);
    load()
      .catch((e) => setErr(errorText(e, 'Could not load tests.')))
      .finally(() => setLoading(false));
  }, [load]);

  if (selected) {
    return <TestDetail testId={selected} onBack={() => setSelected(null)} onChanged={() => load().catch(() => undefined)} />;
  }

  return (
    <div className="space-y-5">
      <div className="bg-white rounded-2xl p-4 border border-slate-200 shadow-xs flex flex-col md:flex-row md:items-center justify-between gap-3">
        <Segmented<'' | Mode> value={modeFilter} options={[{ value: '', label: 'All' }, { value: 'ONLINE', label: 'Online' }, { value: 'OFFLINE', label: 'Offline' }]} onChange={setModeFilter} />
        <button onClick={() => setShowAdd(true)} className="flex items-center justify-center gap-1.5 px-4 py-2 bg-indigo-600 hover:bg-indigo-700 text-white font-bold rounded-xl text-xs transition">
          <Plus className="w-3.5 h-3.5" /> Create Test
        </button>
      </div>

      {err && <p className="text-xs text-rose-700">{err}</p>}

      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-4">
        {tests.map((t) => (
          <button key={t.id} onClick={() => setSelected(t.id)} className="bg-white rounded-2xl p-5 border border-slate-200 shadow-xs hover:shadow-md transition text-left space-y-3">
            <div className="flex items-center justify-between">
              <span className={`flex items-center gap-1 px-2 py-0.5 rounded-full text-[10px] font-bold ${t.mode === 'ONLINE' ? 'bg-indigo-50 text-indigo-700' : 'bg-amber-50 text-amber-700'}`}>
                {t.mode === 'ONLINE' ? <Monitor className="w-3 h-3" /> : <FileText className="w-3 h-3" />} {t.mode}
              </span>
              <span className="text-[10px] text-slate-500">{t.scheduled_date}</span>
            </div>
            <p className="text-sm font-bold text-slate-900">{t.title}</p>
            <p className="text-[11px] text-slate-500">{t.class_name} • {t.batch_name}{t.subject_name ? ` • ${t.subject_name}` : ''}</p>
            <div className="flex items-center justify-between text-[11px] text-slate-500 pt-2 border-t border-slate-100">
              <span>{t.mode === 'ONLINE' ? `${t.questionCount ?? 0} questions` : `${t.total_marks} marks`}</span>
              <span className={`px-2 py-0.5 rounded-full font-bold ${STATUS_STYLES[t.status] || ''}`}>{t.status}</span>
            </div>
          </button>
        ))}
        {!loading && tests.length === 0 && <p className="text-sm text-slate-500 col-span-full text-center py-10">No tests scheduled yet.</p>}
        {loading && <p className="text-sm text-slate-500 col-span-full text-center py-10">Loading...</p>}
      </div>

      {showAdd && (
        <CreateTestModal branchId={branchId} meta={meta} onClose={() => setShowAdd(false)} onCreated={() => { setShowAdd(false); load().catch(() => undefined); }} />
      )}
    </div>
  );
};
