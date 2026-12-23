import { Suspense, lazy, useCallback, useEffect, useState } from 'react';
import { useAuth } from '../../context/AuthContext';
import { TakeTest } from './TakeTest';
import { apiFetch } from '../../services/api';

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

const cardCls = 'rounded-2xl border border-[#ded9cf] bg-white p-5 shadow-sm';
function errorText(e: unknown, fallback = 'Something went wrong.') {
  return e instanceof Error ? e.message : fallback;
}

import { PracticeTests } from './PracticeTests';
const MyTestAnalysis = lazy(() => import('../../academic/StudentsAcademic').then((m) => ({ default: m.MyTestAnalysis })));

export function StudentOnlineTestsPage() {
  const { user } = useAuth();
  const [part, setPart] = useState<'Tests' | 'Analysis' | 'Practice'>('Tests');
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
        <h2 className="text-lg font-bold text-slate-900">{part === 'Tests' ? 'Your tests' : part === 'Analysis' ? 'Test analysis' : 'Practice'}</h2>
        <div className="flex gap-2">
          {(['Tests', 'Analysis', 'Practice'] as const).map((p) => (
            <button key={p} onClick={() => setPart(p)} className={`rounded-full px-4 py-1.5 text-xs font-semibold border transition ${part === p ? 'bg-[#a3161b] text-white border-[#a3161b]' : 'bg-white text-slate-700 border-[#ded9cf] hover:border-[#c28535]'}`}>{p}</button>
          ))}
        </div>
      </div>
      {part === 'Analysis' && (user?.student_id
        ? <Suspense fallback={<p className="text-sm text-slate-500">Loading...</p>}><MyTestAnalysis studentId={String(user.student_id)} name={user.name || user.username} /></Suspense>
        : <p className="text-sm text-slate-500">Analysis is available to students.</p>)}
      {part === 'Practice' && <PracticeTests tests={tests} />}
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
