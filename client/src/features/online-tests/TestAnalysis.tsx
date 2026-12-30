// What a student sees after submitting: accuracy, time, every question at a glance, each subject, the time spent on each
// question, and a question-by-question table with its chapter and concept, the right answer and the solution.
import { Fragment, useEffect, useMemo, useState } from 'react';
import { ArrowLeft } from 'lucide-react';
import { apiFetch } from '../../services/api';
import { AMBER, Bar, BarChart, Card, Chip, Donut, GREEN, GREY, Legend, Pill, RED, StatCard, TabBar } from '../../academic/ui';
import { RichText } from './RichText';

type Status = 'correct' | 'wrong' | 'skipped';
export type AQ = {
  n: number; id: number; text: string; options: Record<string, string>; images: string[]; option_images: string[][];
  subject: string; chapter: string; concept: string; key: string; solution: string; solution_images: string[];
  marks: number; marked: string; status: Status; secs: number; visited: boolean; flagged: boolean;
  batch_right_pct: number; batch_avg_secs: number;
};
export type Analysis = {
  test: { id: number; title: string; duration_minutes: number; total_marks: number };
  marks_obtained: number | null; time_used_secs: number; class_size: number; questions: AQ[];
};

const COLOR = { correct: GREEN, wrong: RED, skipped: AMBER, never: GREY };

export const spent = (s: number) => (s >= 3600 ? `${Math.floor(s / 3600)}h ${Math.floor((s % 3600) / 60)}m` : s >= 60 ? `${Math.floor(s / 60)}m ${s % 60}s` : `${s}s`);

// "never opened" = not visited and not answered; "seen but skipped" = visited without an answer
export const kind = (q: AQ): 'correct' | 'wrong' | 'skipped' | 'never' => (q.status !== 'skipped' ? q.status : q.visited ? 'skipped' : 'never');
const LABEL = { correct: 'Correct', wrong: 'Wrong', skipped: 'Seen, skipped', never: 'Never opened' };
const earned = (q: AQ) => (q.status === 'correct' ? q.marks : 0);

function Detail({ q }: { q: AQ }) {
  return (
    <div className="space-y-3 bg-[#fbf7ee] px-5 py-4">
      <RichText className="text-sm text-slate-900" text={`**Q${q.n}.** ${q.text}`} images={q.images} />
      <div className="grid gap-2 sm:grid-cols-2">
        {['A', 'B', 'C', 'D'].map((l, i) => {
          const right = q.key === l, mine = q.marked === l;
          return (
            <div key={l} className={`flex gap-2 rounded-xl border px-3 py-2 text-sm ${right ? 'border-emerald-500 bg-emerald-50' : mine ? 'border-orange-400 bg-orange-50' : 'border-[#e6e0d6] bg-white'}`}>
              <b>{l}.</b><RichText text={q.options[l]} images={q.option_images?.[i] || []} />
              {right && <span className="ml-auto text-xs font-semibold text-emerald-700">Right answer</span>}
              {mine && !right && <span className="ml-auto text-xs font-semibold text-orange-700">Your answer</span>}
            </div>
          );
        })}
      </div>
      {q.solution || q.solution_images.length ? (
        <div className="rounded-xl border border-[#e6e0d6] bg-white px-4 py-3 text-sm text-slate-800">
          <p className="mb-1 text-xs font-bold uppercase tracking-wide text-slate-500">Solution</p>
          <RichText text={q.solution} images={q.solution_images} />
        </div>
      ) : <p className="text-xs text-slate-500">No solution was saved with this question.</p>}
    </div>
  );
}

type Show = { key?: boolean; yours?: boolean; solution?: boolean };

/** One question for the Question paper / Key answer / Solution / Correct / Incorrect / Skipped tabs. */
function QBlock({ q, show }: { q: AQ; show: Show }) {
  return (
    <div className="rounded-2xl border border-[#ece4da] bg-white p-4">
      <div className="flex items-start justify-between gap-3">
        <RichText className="text-sm text-slate-800" text={`**Q${q.n}.** ${q.text}`} images={q.images} />
        {show.yours && <Pill tone={q.status === 'correct' ? 'green' : q.status === 'wrong' ? 'red' : 'amber'}>{q.status === 'correct' ? 'Correct' : q.status === 'wrong' ? 'Incorrect' : 'Skipped'}</Pill>}
      </div>
      <p className="mt-1 text-[11px] text-slate-500">{q.subject}{q.chapter ? ` · ${q.chapter}` : ''}{q.concept ? ` · ${q.concept}` : ''} · {q.marks} mark{q.marks === 1 ? '' : 's'}</p>
      <div className="mt-3 grid gap-2 sm:grid-cols-2">
        {['A', 'B', 'C', 'D'].map((l, i) => {
          const right = !!show.key && q.key === l, mine = !!show.yours && q.marked === l && q.status === 'wrong';
          return (
            <div key={l} className={`flex gap-2 rounded-xl border px-3 py-2 text-xs ${right ? 'border-emerald-400 bg-emerald-50 font-semibold text-emerald-800' : mine ? 'border-red-300 bg-red-50 text-red-700' : 'border-[#ece4da] text-slate-700'}`}>
              <b>({l})</b><RichText text={q.options[l]} images={q.option_images?.[i] || []} />
              {right && <span className="ml-auto">✓</span>}
              {mine && <span className="ml-auto">✗ your answer</span>}
            </div>
          );
        })}
      </div>
      {show.solution && (
        <div className="mt-3 rounded-xl border border-[#f0dcd0] bg-[#fff8f4] p-3 text-xs text-slate-700">
          <b>Solution.</b>{' '}
          {q.solution || q.solution_images.length ? <RichText text={q.solution} images={q.solution_images} /> : <span className="text-slate-500">No solution was saved with this question.</span>}
        </div>
      )}
    </div>
  );
}

/** `result` is given for a practice round: it is shown once and never saved. Otherwise the saved analysis is fetched. */
export function TestAnalysis({ testId, onBack, result, studentId, backLabel = 'All tests' }: { testId: number; onBack: () => void; result?: Analysis; studentId?: string | number; backLabel?: string }) {
  const [data, setData] = useState<Analysis | null>(result ?? null);
  const [err, setErr] = useState('');
  const [subject, setSubject] = useState('All');
  const [chartSubject, setChartSubject] = useState('');
  const [filter, setFilter] = useState<'all' | 'wrong' | 'skipped' | 'never' | 'flagged' | 'correct'>('all');
  const [open, setOpen] = useState<number | null>(null);
  const [tab, setTab] = useState('Overview');

  useEffect(() => {
    if (result) return;
    apiFetch<Analysis>(`/online-tests/${testId}/my-analysis/${studentId ? `?student_id=${studentId}` : ''}`).then(setData).catch((e) => setErr(e instanceof Error ? e.message : 'Could not load the analysis.'));
  }, [testId, result, studentId]);

  const qs = data?.questions ?? [];
  const subjects = useMemo(() => [...new Set(qs.map((q) => q.subject))], [qs]);
  const chart = chartSubject || subjects[0] || '';
  const counts = useMemo(() => {
    const c = { correct: 0, wrong: 0, skipped: 0, never: 0 };
    qs.forEach((q) => { c[kind(q)] += 1; });
    return c;
  }, [qs]);

  const back = (
    <button data-back onClick={onBack} className="inline-flex items-center gap-2 px-4 py-2 rounded-xl bg-[#a3161b] hover:bg-[#8f1218] text-white text-sm font-bold shadow-md shadow-[#a3161b]/25 ring-2 ring-[#a3161b]/20 transition">
      <ArrowLeft className="w-4 h-4" /> {result ? 'Close' : backLabel}
    </button>
  );
  if (err) return <div className="space-y-3">{back}<Card><p className="py-6 text-center text-sm font-semibold text-red-700">{err}</p></Card></div>;
  if (!data) return <p className="text-sm text-slate-500">Loading your analysis…</p>;

  const attempted = counts.correct + counts.wrong;
  const accuracy = attempted ? (counts.correct / attempted) * 100 : 0;
  const lost = qs.filter((q) => q.status === 'wrong').reduce((a, q) => a + q.marks, 0);
  const flagged = qs.filter((q) => q.flagged);
  const maxSecs = Math.max(1, ...qs.map((q) => q.secs));
  const rows = qs.filter((q) => (subject === 'All' || q.subject === subject) && (
    filter === 'all' || (filter === 'flagged' ? q.flagged : kind(q) === filter)));
  const chips: [typeof filter, string, number][] = [
    ['all', 'All', qs.length], ['wrong', 'Wrong', counts.wrong], ['skipped', 'Skipped', counts.skipped],
    ['never', 'Never opened', counts.never], ['flagged', 'Marked for review', flagged.length], ['correct', 'Correct', counts.correct],
  ];
  const tone = (k: ReturnType<typeof kind>) => (k === 'correct' ? 'green' : k === 'wrong' ? 'red' : 'amber') as 'green' | 'red' | 'amber';

  return (
    <div className="space-y-5">
      {back}
      <div className="flex flex-wrap items-baseline gap-3">
        <h3 className="text-base font-bold font-heading text-slate-900">{data.test.title}</h3>
        {result && <Pill tone="gold">Practice result · not saved</Pill>}
        <span className="text-xs text-slate-500">Score <b className="text-slate-900">{data.marks_obtained ?? 0} / {data.test.total_marks}</b>{!result && data.class_size > 1 ? ` · ${data.class_size} students wrote it` : ''}</span>
      </div>

      <TabBar items={['Overview', 'Question paper', 'Key answer', 'Solution', `Correct (${counts.correct})`, `Incorrect (${counts.wrong})`, `Skipped (${counts.skipped + counts.never})`]} value={tab} onChange={setTab} />

      {tab !== 'Overview' && (() => {
        const list = tab === 'Question paper' || tab === 'Key answer' || tab === 'Solution' ? qs
          : qs.filter((q) => (tab.startsWith('Correct') ? q.status === 'correct' : tab.startsWith('Incorrect') ? q.status === 'wrong' : q.status === 'skipped'));
        const show: Show = tab === 'Question paper' ? {} : tab === 'Key answer' ? { key: true } : tab === 'Solution' ? { key: true, solution: true } : { key: true, yours: true, solution: tab.startsWith('Incorrect') };
        return (
          <div className="space-y-3">
            {tab === 'Key answer' && <Card title="Answer key"><div className="flex flex-wrap gap-2">{qs.map((x) => <span key={x.n} className="rounded-lg border border-[#ece4da] bg-[#faf6ee] px-2.5 py-1 text-xs"><b>{x.n}</b> · <b className="text-emerald-700">{x.key}</b></span>)}</div></Card>}
            {list.length === 0 ? <Card><p className="py-6 text-center text-sm text-slate-500">No questions here.</p></Card> : list.map((q) => <QBlock key={q.id} q={q} show={show} />)}
          </div>
        );
      })()}

      {tab === 'Overview' && <>
      <div className="grid grid-cols-2 lg:grid-cols-4 gap-3">
        <StatCard label="Accuracy" value={`${accuracy.toFixed(1)}%`} suffix={`${counts.correct} right of ${attempted} answered`} tone="gold" />
        <StatCard label="Time used" value={spent(data.time_used_secs)} suffix={`about ${spent(Math.round(data.time_used_secs / Math.max(1, qs.length)))} per question`} tone="slate" />
        <StatCard label="Lost to wrong answers" value={`−${lost}`} suffix={`${counts.wrong} wrong answers`} tone="red" />
        <StatCard label="Marked for review" value={flagged.length} suffix={`${flagged.filter((q) => q.status !== 'skipped').length} of them answered`} tone="green" />
      </div>

      <div className="grid lg:grid-cols-2 gap-5">
        <Card title="Question summary">
          <Donut size={140} centre={`${qs.length}`} centreSub="questions" parts={[
            { label: 'Correct', v: counts.correct, color: GREEN }, { label: 'Wrong', v: counts.wrong, color: RED },
            { label: 'Seen but skipped', v: counts.skipped, color: AMBER }, { label: 'Never opened', v: counts.never, color: GREY },
          ]} />
        </Card>
        <Card title="Subject-wise performance">
          <div className="space-y-3">
            {subjects.map((sb) => {
              const own = qs.filter((q) => q.subject === sb);
              const got = own.reduce((a, q) => a + earned(q), 0), max = own.reduce((a, q) => a + q.marks, 0);
              const byChapter: Record<string, number> = {};
              own.filter((q) => q.status !== 'correct' && q.chapter).forEach((q) => { byChapter[q.chapter] = (byChapter[q.chapter] || 0) + 1; });
              const weak = Object.entries(byChapter).sort((a, b) => b[1] - a[1])[0]?.[0];
              const p = max ? (got / max) * 100 : 0;
              return (
                <div key={sb}>
                  <div className="flex justify-between text-xs mb-1"><span className="font-semibold text-slate-800">{sb} <span className="font-normal text-slate-500">· <b className="text-emerald-700">{own.filter((q) => q.status === 'correct').length}✓</b> <b className="text-red-600">{own.filter((q) => q.status === 'wrong').length}✗</b> · {spent(own.reduce((a, q) => a + q.secs, 0))}</span></span><b>{got}/{max}</b></div>
                  <Bar value={p} color={p >= 70 ? GREEN : p >= 45 ? AMBER : RED} />
                  {weak && <p className="mt-0.5 text-[11px] text-slate-500">Work on: {weak}</p>}
                </div>
              );
            })}
          </div>
        </Card>
      </div>

      <Card title="Time on each question" right={<div className="flex flex-wrap gap-1.5">{subjects.map((sb) => <Chip key={sb} active={chart === sb} onClick={() => setChartSubject(sb)}>{sb}</Chip>)}</div>}>
        <BarChart height={170} data={qs.filter((q) => q.subject === chart).map((q) => ({
          label: String(q.n), title: `Q${q.n}: ${spent(q.secs)} · ${LABEL[kind(q)]}`,
          onClick: () => { setOpen(q.id); document.getElementById(`aq-${q.id}`)?.scrollIntoView({ behavior: 'smooth', block: 'center' }); },
          parts: [{ v: Math.max(q.secs, maxSecs * 0.03), color: COLOR[kind(q)] }],
        }))} />
        <div className="mt-3"><Legend items={[{ label: 'Correct', color: GREEN }, { label: 'Wrong', color: RED }, { label: 'Seen, skipped', color: AMBER }, { label: 'Never opened', color: GREY }]} /></div>
        {qs.length > 0 && (() => { const top = [...qs].sort((a, b) => b.secs - a.secs)[0]!; return <p className="mt-2 text-[11px] text-slate-500">Longest: Q{top.n} ({spent(top.secs)}, {LABEL[kind(top)].toLowerCase()}). Tap a bar to open that question.</p>; })()}
      </Card>

      <Card title="Question by question" right={subjects.length > 1 ? <div className="flex flex-wrap gap-1.5">{['All', ...subjects].map((sb) => <Chip key={sb} active={subject === sb} onClick={() => setSubject(sb)}>{sb}</Chip>)}</div> : undefined}>
        <p className="mb-3 text-[11px] text-slate-500">Tap a question to see it with your answer, the right answer and the solution.</p>
        <div className="mb-3 flex flex-wrap gap-1.5">{chips.map(([k, label, n]) => <Chip key={k} active={filter === k} onClick={() => setFilter(k)}>{label} ({n})</Chip>)}</div>
        <div className="overflow-x-auto">
          <table className="w-full text-xs">
            <thead><tr className="border-b border-[#f0ebe4] text-left text-slate-500">
              <th className="py-2 pr-3">Q</th><th className="pr-3">Chapter · Concept</th><th className="pr-3">Result</th><th className="pr-3">You → Correct</th><th className="pr-3">Your time</th><th className="pr-3">Batch got it right</th><th className="text-right">Marks</th>
            </tr></thead>
            <tbody>
              {rows.length === 0 && <tr><td colSpan={7} className="py-6 text-center text-slate-500">No questions here.</td></tr>}
              {rows.map((q) => {
                const k = kind(q), on = open === q.id;
                return (
                  <Fragment key={q.id}>
                    <tr id={`aq-${q.id}`} onClick={() => setOpen(on ? null : q.id)} className="cursor-pointer border-b border-[#f7f2ec] hover:bg-[#fff6f4]">
                      <td className="py-2 pr-3 font-bold text-slate-800">{q.n}</td>
                      <td className="pr-3"><span className="block font-semibold text-slate-800">{q.chapter || q.subject}</span><span className="text-slate-500">{q.subject}{q.concept ? ` · ${q.concept}` : ''}</span></td>
                      <td className="pr-3"><Pill tone={tone(k)}>{k === 'skipped' ? 'Seen, skipped' : LABEL[k]}</Pill></td>
                      <td className="pr-3 whitespace-nowrap"><b>{q.marked === '-' ? '–' : q.marked}</b> <span className="text-slate-400">→</span> <b className="text-emerald-700">{q.key}</b></td>
                      <td className="pr-3 whitespace-nowrap">{spent(q.secs)} <span className="text-slate-400">avg {spent(q.batch_avg_secs)}</span></td>
                      <td className="pr-3"><div className="flex items-center gap-2"><div className="w-16"><Bar value={q.batch_right_pct} color={AMBER} h="h-1.5" /></div>{q.batch_right_pct}%</div></td>
                      <td className={`text-right font-bold ${q.status === 'correct' ? 'text-emerald-700' : 'text-slate-400'}`}>{q.status === 'correct' ? `+${q.marks}` : 0}</td>
                    </tr>
                    {on && <tr><td colSpan={7} className="p-0"><Detail q={q} /></td></tr>}
                  </Fragment>
                );
              })}
            </tbody>
          </table>
        </div>
      </Card>
      </>}
    </div>
  );
}
