// Practice, test by test: for every test the student has written, the questions they got wrong, skipped or never opened,
// taken like the real test. A practice round is not saved; its result is shown once and closed.
import { useEffect, useState } from 'react';
import { apiFetch } from '../../services/api';
import { TakeTest } from './TakeTest';
import { kind, type Analysis } from './TestAnalysis';

type Row = { id: number; title: string; mode: 'ONLINE' | 'OFFLINE'; subject_name: string | null; scheduled_date: string; question_count?: number; my_submission: { submitted_at: string | null } | null };

const card = 'rounded-2xl border border-[#ded9cf] bg-white p-5 shadow-sm';

export function PracticeTests({ tests }: { tests: Row[] }) {
  // online tests the student submitted, and offline tests whose OMR sheet was marked (they have the paper's questions)
  const written = tests.filter((t) => t.my_submission?.submitted_at && (t.mode === 'ONLINE' || (t.question_count ?? 0) > 0));
  const [data, setData] = useState<Record<number, Analysis | 'error'>>({});
  const [running, setRunning] = useState<{ id: number; set: Analysis } | null>(null);
  const [round, setRound] = useState(0);

  useEffect(() => {
    let live = true;
    written.forEach((t) => {
      apiFetch<Analysis>(`/online-tests/${t.id}/my-analysis/`)
        .then((a) => live && setData((d) => ({ ...d, [t.id]: a })))
        .catch(() => live && setData((d) => ({ ...d, [t.id]: 'error' })));
    });
    return () => { live = false; };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [tests]);

  if (running) return <TakeTest key={round} testId={running.id} practice={running.set} onBack={() => setRunning(null)} />;
  if (!written.length) return <p className="text-sm text-slate-500">Nothing to practise yet. Once you submit a test (or your answer sheet is marked), the questions you got wrong, skipped or never opened will be here to practise.</p>;

  return (
    <div className="space-y-3">
      <p className="text-sm text-slate-600">Pick a test to practise the questions you got wrong, skipped or never opened. It works like the real test. Your practice is not saved: you see the result once, then close it.</p>
      {written.map((t) => {
        const a = data[t.id];
        const left = a && a !== 'error' ? a.questions.filter((q) => kind(q) !== 'correct') : [];
        const count = (k: string) => left.filter((q) => kind(q) === k).length;
        return (
          <div key={t.id} className={`${card} flex flex-wrap items-center justify-between gap-3`}>
            <div className="min-w-0">
              <p className="font-semibold text-slate-900">{t.title}</p>
              <p className="text-sm text-slate-500">{t.subject_name ? `${t.subject_name} • ` : ''}{t.scheduled_date}</p>
              {!a && <p className="mt-1 text-xs text-slate-500">Loading…</p>}
              {a === 'error' && <p className="mt-1 text-xs text-[#a3161b]">Could not load this test.</p>}
              {a && a !== 'error' && (left.length
                ? <p className="mt-1 text-xs text-slate-600"><b>{left.length}</b> to practise · <span className="text-orange-700">{count('wrong')} wrong</span> · {count('skipped')} skipped · {count('never')} never opened</p>
                : <p className="mt-1 text-xs text-emerald-700">You got everything right. Nothing to practise.</p>)}
            </div>
            <button
              disabled={!left.length}
              onClick={() => { if (a && a !== 'error') { setRound((r) => r + 1); setRunning({ id: t.id, set: { ...a, questions: left.map((q, i) => ({ ...q, n: i + 1 })) } }); } }}
              className="rounded-xl bg-[#a3161b] px-4 py-2 text-sm font-semibold text-white hover:opacity-90 disabled:opacity-40"
            >Practise</button>
          </div>
        );
      })}
    </div>
  );
}
