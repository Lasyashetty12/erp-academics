import React, { useEffect, useState } from 'react';
import { apiFetch } from '../services/api';
import { Bar, Card, Empty, GREEN, AMBER, RED, StatCard } from '../academic/ui';
import type { ApiAnalysisTest } from '../academic/sampleData';

const pct = (a: number, b: number) => (b ? Math.round((a / b) * 100) : 0);
const tone = (p: number) => (p >= 70 ? GREEN : p >= 40 ? AMBER : RED);

/** Marks, percentage, rank and subject-wise marks of each test. No questions, answers or practice. */
export const TestResultsOnly: React.FC<{ studentId: string }> = ({ studentId }) => {
  const [tests, setTests] = useState<ApiAnalysisTest[] | null>(null);
  const [error, setError] = useState('');
  useEffect(() => {
    let live = true;
    setTests(null); setError('');
    apiFetch<{ tests: ApiAnalysisTest[] }>(`/online-tests/student/${studentId}/analysis/`).then((r) => live && setTests(r.tests)).catch((e: Error) => live && setError(e.message || 'Could not load the results.'));
    return () => { live = false; };
  }, [studentId]);
  if (error) return <Card><p className="py-8 text-center text-sm text-red-700 font-semibold">{error}</p></Card>;
  if (!tests) return <Card><p className="py-8 text-center text-sm text-slate-500">Loading results…</p></Card>;
  if (!tests.length) return <Card><Empty text="No test results yet. They appear here once a test has been taken." /></Card>;
  const total = tests.reduce((a, t) => a + t.marks, 0);
  const max = tests.reduce((a, t) => a + t.max, 0);
  return (
    <div className="space-y-4">
      <div className="grid grid-cols-3 gap-3">
        <StatCard label="Tests" value={tests.length} tone="slate" />
        <StatCard label="Overall" value={pct(total, max)} suffix="%" tone="green" />
        <StatCard label="Best rank" value={Math.min(...tests.map((t) => t.rank || 9999)) === 9999 ? '-' : Math.min(...tests.map((t) => t.rank || 9999))} tone="gold" />
      </div>
      {tests.map((t) => {
        const p = pct(t.marks, t.max);
        return (
          <Card key={t.id} title={t.name} right={<span className="text-[11px] text-slate-500">{new Date(t.date).toLocaleDateString('en-GB', { day: 'numeric', month: 'short', year: 'numeric' })}</span>}>
            <div className="flex flex-wrap items-center gap-x-8 gap-y-2">
              <p className="text-2xl font-extrabold text-slate-900">{t.marks}<span className="text-sm font-semibold text-slate-500"> / {t.max}</span></p>
              <p className="text-sm font-semibold" style={{ color: tone(p) }}>{p}%</p>
              <p className="text-xs text-slate-600">Rank <b className="text-slate-900">{t.rank || '-'}</b> of {t.class_size}</p>
              {t.class_avg != null && <p className="text-xs text-slate-600">Class average <b className="text-slate-900">{Math.round(t.class_avg)}%</b></p>}
              {t.top != null && <p className="text-xs text-slate-600">Topper <b className="text-slate-900">{Math.round(t.top)}%</b></p>}
            </div>
            {t.subjects.length > 0 && (
              <ul className="mt-3 space-y-2">
                {t.subjects.map((s) => { const sp = pct(s.marks, s.max); return (
                  <li key={s.subject} className="flex items-center gap-3 text-xs"><span className="w-28 shrink-0 font-semibold text-slate-700">{s.subject}</span><Bar value={sp} color={tone(sp)} h="h-1.5" /><span className="w-24 text-right text-slate-600">{s.marks} / {s.max}</span></li>
                ); })}
              </ul>
            )}
          </Card>
        );
      })}
    </div>
  );
};
