import { Suspense, lazy, useCallback, useEffect, useRef, useState } from 'react';
import { ArrowLeft, Clock, Trophy } from 'lucide-react';
import { apiFetch } from '../../services/api';
import { useAuth } from '../../context/AuthContext';

type Option = 'A' | 'B' | 'C' | 'D';

type TestRow = {
  id: number;
  title: string;
  mode: 'ONLINE' | 'OFFLINE';
  status: string;
  subject_name: string | null;
  scheduled_date: string;
  start_time: string | null;
  duration_minutes: number;
  total_marks: number;
  opens_at: string | null;
  closes_at: string | null;
  my_submission: { marks_obtained: number | null; submitted_at: string | null } | null;
};

type Question = {
  id: number;
  question_text: string;
  option_a: string;
  option_b: string;
  option_c: string;
  option_d: string;
  marks: number;
};

type Detail = { test: TestRow; questions: Question[]; server_time: string };

const cardCls = 'rounded-2xl border border-[#ded9cf] bg-white p-5 shadow-sm';
const btnGold =
  'inline-flex items-center gap-2 rounded-xl bg-[#c28535] px-4 py-2 text-sm font-semibold text-white hover:opacity-90 disabled:opacity-50';
const btnGhost =
  'inline-flex items-center gap-2 rounded-xl border border-[#ded9cf] bg-white px-3 py-2 text-sm text-slate-700 hover:bg-[#fdfcfb]';
const OPTIONS: Option[] = ['A', 'B', 'C', 'D'];

function draftKey(testId: number) {
  return `online-test-draft-${testId}`;
}

function readDraft(testId: number): Record<string, string> {
  try {
    return JSON.parse(localStorage.getItem(draftKey(testId)) || '{}') as Record<string, string>;
  } catch {
    return {};
  }
}

function writeDraft(testId: number, answers: Record<string, string>) {
  try {
    localStorage.setItem(draftKey(testId), JSON.stringify(answers));
  } catch {
    // Storage can be full or blocked; the answers still go to the server on submit.
  }
}

function clock(seconds: number) {
  const m = Math.floor(seconds / 60);
  const s = seconds % 60;
  return `${m}:${String(s).padStart(2, '0')}`;
}

function errorText(e: unknown, fallback = 'Something went wrong.') {
  return e instanceof Error ? e.message : fallback;
}

function TakeTest({ testId, onBack }: { testId: number; onBack: () => void }) {
  useEffect(() => { document.body.setAttribute('data-no-refresh', '1'); return () => document.body.removeAttribute('data-no-refresh'); }, []); // a running test is never reloaded under the student
  const [detail, setDetail] = useState<Detail | null>(null);
  const [answers, setAnswers] = useState<Record<string, string>>({});
  const [err, setErr] = useState<string | null>(null);
  const [result, setResult] = useState<{ marks_obtained: number; total_marks: number } | null>(null);
  const [submitting, setSubmitting] = useState(false);
  const [remaining, setRemaining] = useState<number | null>(null);
  const submittedRef = useRef(false);

  useEffect(() => {
    let alive = true;
    (async () => {
      try {
        const [d, mine] = await Promise.all([
          apiFetch<Detail>(`/online-tests/${testId}/`),
          apiFetch<{ submission: { marks_obtained: number | null } | null }>(
            `/online-tests/${testId}/my-submission/`,
          ),
        ]);
        if (!alive) return;
        setDetail(d);
        if (mine.submission) {
          submittedRef.current = true;
          setResult({
            marks_obtained: mine.submission.marks_obtained ?? 0,
            total_marks: d.test.total_marks,
          });
        } else {
          setAnswers(readDraft(testId));
        }
      } catch (e) {
        if (alive) setErr(errorText(e, 'Could not open this test.'));
      }
    })();
    return () => {
      alive = false;
    };
  }, [testId]);

  const submit = useCallback(async () => {
    if (submittedRef.current) return;
    submittedRef.current = true;
    setSubmitting(true);
    setErr(null);
    try {
      const r = await apiFetch<{ marks_obtained: number; total_marks: number }>(
        `/online-tests/${testId}/submit/`,
        {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ answers }),
        },
      );
      setResult(r);
      try {
        localStorage.removeItem(draftKey(testId));
      } catch {
        // Nothing to clean up if storage is unavailable.
      }
    } catch (e) {
      submittedRef.current = false;
      setErr(errorText(e, 'Could not submit the test.'));
    } finally {
      setSubmitting(false);
    }
  }, [answers, testId]);

  // Countdown from the server's clock, so a wrong clock on the student's device does not matter.
  useEffect(() => {
    if (!detail?.test.closes_at || result) return;
    const closes = Date.parse(detail.test.closes_at);
    const offset = Date.parse(detail.server_time) - Date.now();
    const tick = () => setRemaining(Math.max(0, Math.floor((closes - (Date.now() + offset)) / 1000)));
    tick();
    const id = window.setInterval(tick, 1000);
    return () => window.clearInterval(id);
  }, [detail, result]);

  // Time is up: send whatever has been answered.
  useEffect(() => {
    if (remaining === 0 && !result) {
      void submit();
    }
  }, [remaining, result, submit]);

  const choose = (questionId: number, option: Option) => {
    setAnswers((prev) => {
      const next = { ...prev, [String(questionId)]: option };
      writeDraft(testId, next);
      return next;
    });
  };

  if (err && !detail) {
    return (
      <div className="space-y-4">
        <button onClick={onBack} className={btnGhost}>
          <ArrowLeft className="h-4 w-4" /> Back
        </button>
        <p className="text-sm text-[#a3161b]">{err}</p>
      </div>
    );
  }
  if (!detail) return <p className="text-sm text-slate-500">Loading...</p>;

  const { test, questions } = detail;

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <button onClick={onBack} className={btnGhost}>
          <ArrowLeft className="h-4 w-4" /> All tests
        </button>
        {remaining !== null && !result && (
          <span className="inline-flex items-center gap-2 rounded-xl bg-[#f6efe4] px-3 py-2 text-sm font-semibold text-[#8a5a1f]">
            <Clock className="h-4 w-4" /> {clock(remaining)}
          </span>
        )}
      </div>

      <div className={cardCls}>
        <h2 className="text-lg font-bold text-slate-900">{test.title}</h2>
        <p className="mt-1 text-sm text-slate-500">
          {test.subject_name ? `${test.subject_name} • ` : ''}
          {test.duration_minutes} min • {test.total_marks} marks
        </p>
      </div>

      {result && (
        <div className={`${cardCls} flex items-center gap-3`}>
          <Trophy className="h-6 w-6 text-[#c28535]" />
          <div>
            <p className="font-semibold text-slate-900">
              Score: {result.marks_obtained} / {result.total_marks}
            </p>
            <p className="text-sm text-slate-500">Your answers have been recorded.</p>
          </div>
        </div>
      )}

      {err && <p className="text-sm text-[#a3161b]">{err}</p>}

      {test.mode !== 'ONLINE' && <p className="text-sm text-slate-500">This is an offline test. Answers are not taken here.</p>}

      {test.mode === 'ONLINE' && !result && (
        <>
          <ol className="space-y-4">
            {questions.map((item, i) => (
              <li key={item.id} className={cardCls}>
                <p className="font-medium text-slate-900">
                  {i + 1}. {item.question_text}
                </p>
                <div className="mt-3 grid gap-2 sm:grid-cols-2">
                  {OPTIONS.map((o) => {
                    const text = item[`option_${o.toLowerCase()}` as 'option_a'];
                    const checked = answers[String(item.id)] === o;
                    return (
                      <label
                        key={o}
                        className={`flex cursor-pointer items-center gap-3 rounded-xl border px-3 py-2 text-sm transition ${
                          checked ? 'border-[#c28535] bg-[#fdf7ee]' : 'border-[#ded9cf] hover:bg-[#fdfcfb]'
                        }`}
                      >
                        <input
                          type="radio"
                          name={`q-${item.id}`}
                          checked={checked}
                          onChange={() => choose(item.id, o)}
                          className="accent-[#c28535]"
                        />
                        <span>
                          {o}. {text}
                        </span>
                      </label>
                    );
                  })}
                </div>
              </li>
            ))}
          </ol>

          <div className="flex items-center justify-between gap-3">
            <p className="text-sm text-slate-500">
              {Object.keys(answers).length} of {questions.length} answered
            </p>
            <button
              disabled={submitting || questions.length === 0}
              onClick={() => {
                if (window.confirm('Submit your answers? You cannot change them after submitting.')) void submit();
              }}
              className={btnGold}
            >
              {submitting ? 'Submitting...' : 'Submit test'}
            </button>
          </div>
        </>
      )}
    </div>
  );
}

const PracticeCenter = lazy(() => import('../../academic/StudentViews').then((m) => ({ default: m.PracticeCenter })));

export function StudentOnlineTestsPage() {
  const { user } = useAuth();
  const [part, setPart] = useState<'Tests' | 'Practice'>('Tests');
  const [tests, setTests] = useState<TestRow[]>([]);
  const [loading, setLoading] = useState(true);
  const [err, setErr] = useState<string | null>(null);
  const [openId, setOpenId] = useState<number | null>(null);

  const load = useCallback(async () => {
    const data = await apiFetch<{ tests: TestRow[] }>('/online-tests/');
    setTests(data.tests ?? []);
  }, []);

  useEffect(() => {
    load()
      .catch((e) => setErr(errorText(e, 'Could not load your tests.')))
      .finally(() => setLoading(false));
  }, [load]);

  // Arrived through a shared test link: open that test straight away.
  useEffect(() => {
    try {
      const id = Number(sessionStorage.getItem('attend-test'));
      if (id) { sessionStorage.removeItem('attend-test'); setPart('Tests'); setOpenId(id); }
    } catch { /* ignore */ }
  }, []);

  if (openId !== null) {
    return (
      <TakeTest
        testId={openId}
        onBack={() => {
          setOpenId(null);
          load().catch(() => undefined);
        }}
      />
    );
  }

  return (
    <div className="space-y-3">
      <div className="flex items-center justify-between gap-3 flex-wrap">
        <h2 className="text-lg font-bold text-slate-900">{part === 'Tests' ? 'Your tests' : 'Practice'}</h2>
        <div className="flex gap-2">
          {(['Tests', 'Practice'] as const).map((p) => (
            <button key={p} onClick={() => setPart(p)} className={`rounded-full px-4 py-1.5 text-xs font-semibold border transition ${part === p ? 'bg-[#a3161b] text-white border-[#a3161b]' : 'bg-white text-slate-700 border-[#ded9cf] hover:border-[#c28535]'}`}>{p}</button>
          ))}
        </div>
      </div>
      {part === 'Practice' && (user?.student_id
        ? <Suspense fallback={<p className="text-sm text-slate-500">Loading...</p>}><PracticeCenter studentId={user.student_id} /></Suspense>
        : <p className="text-sm text-slate-500">Practice is available to students.</p>)}
      {part === 'Tests' && <>
      {loading && <p className="text-sm text-slate-500">Loading...</p>}
      {err && <p className="text-sm text-[#a3161b]">{err}</p>}
      {!loading && !err && tests.length === 0 && <p className="text-sm text-slate-500">No tests for your class yet.</p>}
      {tests.map((t) => (
        <button
          key={t.id}
          onClick={() => setOpenId(t.id)}
          className={`${cardCls} block w-full text-left transition hover:border-[#c28535]`}
        >
          <div className="flex flex-wrap items-center justify-between gap-2">
            <span className="font-semibold text-slate-900">{t.title}</span>
            {t.my_submission ? (
              <span className="rounded-full bg-[#f6efe4] px-2.5 py-0.5 text-xs font-medium text-[#8a5a1f]">
                Score {t.my_submission.marks_obtained ?? 0} / {t.total_marks}
              </span>
            ) : (
              <span className="rounded-full bg-slate-100 px-2.5 py-0.5 text-xs font-medium text-slate-600">
                {t.status}
              </span>
            )}
          </div>
          <p className="mt-1 text-sm text-slate-500">
            {t.subject_name ? `${t.subject_name} • ` : ''}
            {t.mode === 'ONLINE' ? 'Online' : 'Offline'} • {t.scheduled_date}
            {t.start_time ? ` ${t.start_time}` : ''} • {t.duration_minutes} min
          </p>
        </button>
      ))}
      </>}
    </div>
  );
}
