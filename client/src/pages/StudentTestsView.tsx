import React, { useCallback, useEffect, useRef, useState } from 'react';
import { apiFetch } from '../services/api';
import { useAuth } from '../context/AuthContext';
import { Award, Download, FileText, ListChecks, Monitor, X } from 'lucide-react';

// Student side of the tests module, on the demo API:
//   GET /students/me/profile, GET /tests?class_id&batch_id, GET /tests/:id,
//   POST /tests/:id/submit, GET /tests/:id/my-submission?student_id=

type Option = 'A' | 'B' | 'C' | 'D';
type Answers = Record<string, Option>;

interface Submission {
  id: string;
  marks_obtained: number | null;
  answers_json: string | null;
  submitted_at: string | null;
}
interface TestRow {
  id: string;
  title: string;
  mode: 'ONLINE' | 'OFFLINE';
  status: 'SCHEDULED' | 'LIVE' | 'COMPLETED' | 'CANCELLED';
  class_id: string;
  batch_id: string;
  subject_name: string | null;
  scheduled_date: string;
  start_time: string | null;
  duration_minutes: number;
  total_marks: number;
  question_paper_url: string | null;
  questionCount?: number;
  opens_at: string | null;
  closes_at: string | null;
  my_submission?: Submission | null;
}
interface Question {
  id: string;
  question_text: string;
  option_a: string;
  option_b: string;
  option_c: string;
  option_d: string;
  marks: number;
  sort_order: number;
}
interface Detail {
  test: TestRow;
  questions: Question[];
  server_time: string;
}

const STATUS_STYLES: Record<string, string> = {
  SCHEDULED: 'bg-slate-100 text-slate-700',
  LIVE: 'bg-emerald-50 text-emerald-700',
  COMPLETED: 'bg-indigo-50 text-indigo-700',
  CANCELLED: 'bg-rose-50 text-rose-700',
};
const OPTIONS: Option[] = ['A', 'B', 'C', 'D'];
const primaryBtn = 'w-full py-2.5 bg-indigo-600 hover:bg-indigo-700 text-white font-bold rounded-xl text-xs transition disabled:opacity-50';
const JSON_HEADERS = { 'Content-Type': 'application/json' };

// Answers in progress are kept on the device, so a refresh or crash mid-test loses nothing.
const draftKey = (studentId: string, testId: string) => `erp:test-draft:${studentId}:${testId}`;
function readDraft(key: string): Answers {
  try {
    const raw = localStorage.getItem(key);
    return raw ? (JSON.parse(raw) as Answers) : {};
  } catch {
    return {};
  }
}
function saveDraft(key: string, answers: Answers) {
  try {
    localStorage.setItem(key, JSON.stringify(answers));
  } catch {
    /* storage full or disabled: the test still works */
  }
}
function forgetDraft(key: string) {
  try {
    localStorage.removeItem(key);
  } catch {
    /* nothing to clean up */
  }
}
function formatCountdown(ms: number) {
  const total = Math.max(0, Math.ceil(ms / 1000));
  const hours = Math.floor(total / 3600);
  const minutes = Math.floor((total % 3600) / 60);
  const seconds = String(total % 60).padStart(2, '0');
  return hours ? `${hours}:${String(minutes).padStart(2, '0')}:${seconds}` : `${minutes}:${seconds}`;
}
function errorText(e: unknown, fallback = 'Something went wrong.') {
  return e instanceof Error ? e.message : fallback;
}

function AttemptModal({ testId, studentId, onClose, onDone }: { testId: string; studentId: string; onClose: () => void; onDone: (message: string) => void }) {
  const storageKey = draftKey(studentId, testId);
  const [detail, setDetail] = useState<Detail | null>(null);
  const [answers, setAnswers] = useState<Answers>(() => readDraft(storageKey));
  const [loadError, setLoadError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);
  const [submitError, setSubmitError] = useState<string | null>(null);
  const [clockOffset, setClockOffset] = useState(0);
  const [now, setNow] = useState(() => Date.now());
  const autoSubmitted = useRef(false);

  useEffect(() => {
    saveDraft(storageKey, answers);
  }, [storageKey, answers]);

  useEffect(() => {
    apiFetch<Detail>(`/tests/${testId}`)
      .then((d) => {
        setClockOffset(Date.parse(d.server_time) - Date.now());
        setDetail(d);
      })
      .catch((e) => setLoadError(errorText(e, 'Failed to load test.')));
  }, [testId]);

  const submit = useCallback(async () => {
    setSubmitting(true);
    setSubmitError(null);
    try {
      const res = await apiFetch<{ marksObtained: number; totalMarks: number }>(`/tests/${testId}/submit`, {
        method: 'POST',
        headers: JSON_HEADERS,
        body: JSON.stringify({ student_id: studentId, answers }),
      });
      forgetDraft(storageKey);
      onDone(`Test submitted! You scored ${res.marksObtained} / ${res.totalMarks}.`);
    } catch (e) {
      const message = errorText(e, 'Could not submit.');
      if (/already submitted|time is over|no longer accepts|closed|cancelled|not open/i.test(message)) {
        // A final answer from the server: drop the draft and close.
        forgetDraft(storageKey);
        onDone(message);
      } else {
        setSubmitError(`${message} Your answers are saved on this device, so press Submit again.`);
      }
    } finally {
      setSubmitting(false);
    }
  }, [answers, onDone, storageKey, studentId, testId]);

  const closesAt = detail?.test.closes_at ? Date.parse(detail.test.closes_at) : null;
  const remaining = closesAt === null ? null : closesAt - (now + clockOffset);

  useEffect(() => {
    if (closesAt === null) return;
    const id = window.setInterval(() => setNow(Date.now()), 1000);
    return () => window.clearInterval(id);
  }, [closesAt]);

  useEffect(() => {
    // When the countdown reaches zero, send what the student has, once.
    if (remaining === null || remaining > 0 || autoSubmitted.current) return;
    if (!detail || submitting || detail.questions.length === 0) return;
    autoSubmitted.current = true;
    void submit();
  }, [remaining, detail, submitting, submit]);

  const questions = detail ? [...detail.questions].sort((a, b) => a.sort_order - b.sort_order) : [];

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/60 p-4 backdrop-blur-xs overflow-y-auto">
      <div className="bg-white rounded-3xl shadow-2xl max-w-2xl w-full overflow-hidden border border-[#ded9cf] my-8">
        <div className="bg-[#fdfcfb] p-5 border-b border-[#ded9cf] flex items-center justify-between">
          <div>
            <h3 className="font-bold text-base text-slate-900 font-heading flex items-center gap-2">
              <ListChecks className="w-4 h-4 text-indigo-600" /> {detail?.test.title || 'Attempt Test'}
            </h3>
            {detail && (
              <p className="text-xs text-slate-500">
                {detail.test.subject_name ? `${detail.test.subject_name} • ` : ''}
                {questions.length} questions • {detail.test.total_marks} marks
              </p>
            )}
          </div>
          {remaining !== null && (
            <span className={`ml-auto mr-3 px-3 py-1 rounded-full text-xs font-bold tabular-nums ${remaining < 5 * 60 * 1000 ? 'bg-rose-50 text-rose-700' : 'bg-indigo-50 text-indigo-700'}`} aria-live="polite">
              {remaining > 0 ? `${formatCountdown(remaining)} left` : 'Time is up'}
            </span>
          )}
          <button onClick={onClose} aria-label="Close" className="w-8 h-8 rounded-full bg-slate-100 hover:bg-slate-200 text-slate-600 flex items-center justify-center"><X className="w-3.5 h-3.5" /></button>
        </div>

        {!detail && !loadError && <div className="p-12 text-center"><div className="animate-spin rounded-full h-8 w-8 border-b-2 border-indigo-600 mx-auto" /></div>}
        {loadError && <p className="p-6 text-xs text-rose-700">{loadError}</p>}

        {detail && (
          <div className="p-6 space-y-5 max-h-[65vh] overflow-y-auto">
            {questions.map((q, i) => (
              <div key={q.id} className="p-4 rounded-2xl border border-[#ded9cf] bg-[#fdfcfb] space-y-2.5">
                <p className="text-xs font-bold text-slate-800">{i + 1}. {q.question_text} <span className="text-slate-500 font-medium">({q.marks} mk)</span></p>
                <div className="grid grid-cols-1 sm:grid-cols-2 gap-2">
                  {OPTIONS.map((opt) => {
                    const text = q[`option_${opt.toLowerCase()}` as 'option_a'];
                    const selected = answers[q.id] === opt;
                    return (
                      <button key={opt} type="button" onClick={() => setAnswers((s) => ({ ...s, [q.id]: opt }))} className={`text-left px-3 py-2 rounded-xl text-xs font-semibold border transition ${selected ? 'bg-indigo-600 border-indigo-600 text-white' : 'bg-white border-[#ded9cf] text-slate-700 hover:border-indigo-300'}`}>
                        {opt}) {text}
                      </button>
                    );
                  })}
                </div>
              </div>
            ))}
            {questions.length === 0 && <p className="text-center text-slate-500 text-xs py-8">No questions found for this test.</p>}
          </div>
        )}

        {detail && (
          <div className="p-5 border-t border-[#ded9cf] flex flex-col sm:flex-row sm:items-center justify-between gap-3">
            <div className="text-[11px] text-slate-500">
              {Object.keys(answers).length} / {questions.length} answered
              {submitError && <p className="text-rose-700 mt-1">{submitError}</p>}
            </div>
            <button
              onClick={() => { if (window.confirm('Submit your answers? You cannot change them after submitting.')) void submit(); }}
              disabled={submitting || questions.length === 0}
              className="px-5 py-2.5 bg-indigo-600 hover:bg-indigo-700 text-white font-bold rounded-xl text-xs transition disabled:opacity-50"
            >
              {submitting ? 'Submitting...' : 'Submit Test'}
            </button>
          </div>
        )}
      </div>
    </div>
  );
}

function ResultsModal({ testId, studentId, onClose }: { testId: string; studentId: string; onClose: () => void }) {
  const [test, setTest] = useState<TestRow | null>(null);
  const [questions, setQuestions] = useState<Question[]>([]);
  const [submission, setSubmission] = useState<Submission | null>(null);
  const [err, setErr] = useState<string | null>(null);

  useEffect(() => {
    Promise.all([
      apiFetch<{ test: TestRow; questions: Question[] }>(`/tests/${testId}`),
      apiFetch<{ submission: Submission | null }>(`/tests/${testId}/my-submission?student_id=${studentId}`),
    ])
      .then(([d, mine]) => {
        setTest(d.test);
        setQuestions(d.questions ?? []);
        setSubmission(mine.submission);
      })
      .catch((e) => setErr(errorText(e, 'Failed to load your answers.')));
  }, [testId, studentId]);

  let myAnswers: Answers = {};
  try {
    myAnswers = submission?.answers_json ? (JSON.parse(submission.answers_json) as Answers) : {};
  } catch {
    myAnswers = {};
  }

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/60 p-4 backdrop-blur-xs overflow-y-auto">
      <div className="bg-white rounded-3xl shadow-2xl max-w-2xl w-full overflow-hidden border border-[#ded9cf] my-8">
        <div className="bg-[#fdfcfb] p-5 border-b border-[#ded9cf] flex items-center justify-between">
          <div>
            <h3 className="font-bold text-base text-slate-900 font-heading flex items-center gap-2"><Award className="w-4 h-4 text-emerald-600" /> {test?.title || 'Your Answers'}</h3>
            {test && submission && <p className="text-xs text-slate-500">Marks: {submission.marks_obtained ?? 0} / {test.total_marks}</p>}
          </div>
          <button onClick={onClose} aria-label="Close" className="w-8 h-8 rounded-full bg-slate-100 hover:bg-slate-200 text-slate-600 flex items-center justify-center"><X className="w-3.5 h-3.5" /></button>
        </div>
        {!test && !err && <div className="p-12 text-center"><div className="animate-spin rounded-full h-8 w-8 border-b-2 border-indigo-600 mx-auto" /></div>}
        {err && <p className="p-6 text-xs text-rose-700">{err}</p>}
        {test && (
          <div className="p-6 space-y-4 max-h-[65vh] overflow-y-auto">
            {questions.map((q, i) => (
              <div key={q.id} className="p-4 rounded-2xl border border-[#ded9cf] bg-[#fdfcfb] space-y-1.5 text-xs">
                <p className="font-bold text-slate-800">{i + 1}. {q.question_text} <span className="text-slate-500 font-medium">({q.marks} mk)</span></p>
                <p className="text-slate-500">A) {q.option_a} &nbsp; B) {q.option_b} &nbsp; C) {q.option_c} &nbsp; D) {q.option_d}</p>
                <p className="font-bold text-indigo-700">Your answer: {myAnswers[q.id] || 'Not answered'}</p>
              </div>
            ))}
            {questions.length === 0 && <p className="text-center text-slate-500 text-xs py-8">No questions found for this test.</p>}
          </div>
        )}
      </div>
    </div>
  );
}

export const StudentTestsView: React.FC = () => {
  const { user } = useAuth();
  const studentId = user?.student_id || '';
  const [profile, setProfile] = useState<{ class_id: string; batch_id: string } | null>(null);
  const [tests, setTests] = useState<TestRow[]>([]);
  const [loading, setLoading] = useState(true);
  const [err, setErr] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [attemptId, setAttemptId] = useState<string | null>(null);
  const [resultsId, setResultsId] = useState<string | null>(null);
  // Re-check which tests are open every 15 s (local clock only, no requests).
  const [clock, setClock] = useState(() => Date.now());

  useEffect(() => {
    const id = window.setInterval(() => setClock(Date.now()), 15000);
    return () => window.clearInterval(id);
  }, []);

  const load = useCallback(async () => {
    const p = await apiFetch<{ profile: { class_id: string; batch_id: string } | null }>('/students/me/profile');
    if (!p.profile) {
      setProfile(null);
      setTests([]);
      return;
    }
    setProfile(p.profile);
    const qs = new URLSearchParams({ class_id: p.profile.class_id || '', batch_id: p.profile.batch_id || '' });
    const res = await apiFetch<{ tests: TestRow[] }>(`/tests?${qs.toString()}`);
    setTests((res.tests || []).filter((t) => t.class_id === p.profile?.class_id && t.batch_id === p.profile?.batch_id));
  }, []);

  useEffect(() => {
    load()
      .catch((e) => setErr(errorText(e, 'Could not load your tests.')))
      .finally(() => setLoading(false));
  }, [load]);

  const sorted = [...tests].sort((a, b) => (a.scheduled_date < b.scheduled_date ? 1 : -1));

  return (
    <div className="space-y-5 max-w-5xl mx-auto">
      {notice && <div className="p-3 rounded-xl bg-emerald-50 border border-emerald-200 text-emerald-800 text-xs font-semibold">{notice}</div>}
      {err && <p className="text-xs text-rose-700">{err}</p>}

      {loading ? (
        <div className="flex items-center justify-center p-16"><div className="animate-spin rounded-full h-8 w-8 border-b-2 border-indigo-600" /></div>
      ) : sorted.length === 0 ? (
        <div className="p-12 text-center bg-[#fdfcfb] rounded-3xl border border-[#ded9cf] text-slate-500 text-sm">No tests have been assigned to your class yet.</div>
      ) : (
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-4">
          {sorted.map((t) => {
            const submission = t.my_submission ?? null;
            const opensAt = t.opens_at ? Date.parse(t.opens_at) : null;
            const closesAt = t.closes_at ? Date.parse(t.closes_at) : null;
            const notOpenYet = opensAt !== null && clock < opensAt;
            const timeOver = closesAt !== null && clock > closesAt;
            const canAttempt = t.mode === 'ONLINE' && !submission && (t.status === 'LIVE' || t.status === 'SCHEDULED') && !notOpenYet && !timeOver;

            return (
              <div key={t.id} className="bg-[#fdfcfb] rounded-3xl p-5 border border-[#ded9cf] shadow-2xs space-y-3">
                <div className="flex items-center justify-between">
                  <span className={`flex items-center gap-1 px-2 py-0.5 rounded-full text-[10px] font-bold ${t.mode === 'ONLINE' ? 'bg-indigo-50 text-indigo-700' : 'bg-amber-50 text-amber-700'}`}>
                    {t.mode === 'ONLINE' ? <Monitor className="w-3 h-3" /> : <FileText className="w-3 h-3" />} {t.mode}
                  </span>
                  <span className={`px-2 py-0.5 rounded-full text-[10px] font-bold ${STATUS_STYLES[t.status] || 'bg-slate-100 text-slate-700'}`}>{t.status}</span>
                </div>
                <div>
                  <p className="text-sm font-bold text-slate-900">{t.title}</p>
                  <p className="text-[11px] text-slate-500">{t.subject_name ? `${t.subject_name} • ` : ''}{t.scheduled_date}{t.start_time ? ` • ${t.start_time}` : ''}</p>
                </div>
                <div className="flex items-center justify-between text-[11px] text-slate-500 pt-2 border-t border-[#f2eee6]">
                  <span>{t.total_marks} marks</span>
                  {t.mode === 'ONLINE' && <span>{t.questionCount ?? 0} questions</span>}
                </div>
                {t.mode === 'ONLINE' && submission && (
                  <div className="flex items-center justify-between pt-1">
                    <span className="inline-flex items-center gap-1.5 px-3 py-1.5 bg-emerald-50 text-emerald-800 rounded-xl text-xs font-bold">
                      <Award className="w-3.5 h-3.5" /> Marks: {submission.marks_obtained ?? 0} / {t.total_marks}
                    </span>
                    <button onClick={() => setResultsId(t.id)} className="text-[11px] font-bold text-indigo-700 hover:underline">View your answers</button>
                  </div>
                )}
                {canAttempt && studentId && <button onClick={() => setAttemptId(t.id)} className={primaryBtn}>Attempt Test</button>}
                {t.mode === 'ONLINE' && !submission && notOpenYet && opensAt !== null && (
                  <p className="text-center text-[11px] font-semibold text-slate-500">Opens {new Date(opensAt).toLocaleString([], { dateStyle: 'medium', timeStyle: 'short' })}</p>
                )}
                {t.mode === 'ONLINE' && !submission && timeOver && <p className="text-center text-[11px] font-semibold text-rose-700">Time is over — not submitted</p>}
                {t.mode === 'OFFLINE' && t.question_paper_url && (
                  <a href={t.question_paper_url} target="_blank" rel="noreferrer" className="flex items-center justify-center gap-1.5 w-full py-2.5 bg-amber-50 hover:bg-amber-100 text-amber-800 font-bold rounded-xl text-xs transition">
                    <Download className="w-3.5 h-3.5" /> Question Paper
                  </a>
                )}
              </div>
            );
          })}
        </div>
      )}

      {attemptId && studentId && (
        <AttemptModal
          testId={attemptId}
          studentId={studentId}
          onClose={() => setAttemptId(null)}
          onDone={(message) => {
            setAttemptId(null);
            setNotice(message);
            load().catch(() => undefined);
          }}
        />
      )}
      {resultsId && studentId && <ResultsModal testId={resultsId} studentId={studentId} onClose={() => setResultsId(null)} />}
      {profile === null && !loading && !err && <p className="text-xs text-slate-500">Your student profile is not linked to a class yet.</p>}
    </div>
  );
};
