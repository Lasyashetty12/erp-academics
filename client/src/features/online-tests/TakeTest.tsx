// A student attending an online test: one question at a time, a palette of all questions, mark for review, and the time
// spent on every question counted as they go (it is sent with the answers and shown in the analysis afterwards).
import { useCallback, useEffect, useRef, useState } from 'react';
import { createPortal } from 'react-dom';
import { ArrowLeft, Clock, Maximize2 } from 'lucide-react';
import { apiFetch } from '../../services/api';
import { RichText } from './RichText';
import { TestAnalysis, type Analysis } from './TestAnalysis';

type Option = 'A' | 'B' | 'C' | 'D';
const OPTIONS: Option[] = ['A', 'B', 'C', 'D'];

type TestRow = { id: number; title: string; mode: 'ONLINE' | 'OFFLINE'; subject_name: string | null; duration_minutes: number; total_marks: number; closes_at: string | null; opens_at?: string | null; question_count?: number };
type Question = {
  id: number; question_text: string; option_a: string; option_b: string; option_c: string; option_d: string; marks: number;
  images?: string[]; option_images?: string[][]; subject_name?: string; chapter?: string; concept?: string;
};
type Detail = { test: TestRow; questions: Question[]; server_time: string; locked?: boolean };
type Draft = { answers: Record<string, string>; marked: Record<string, boolean>; visited: Record<string, boolean>; secs: Record<string, number>; idx: number; elapsed: number };

const draftKey = (id: number) => `online-test-draft-${id}`;
function readDraft(id: number): Draft {
  const empty: Draft = { answers: {}, marked: {}, visited: {}, secs: {}, idx: 0, elapsed: 0 };
  try {
    const d = JSON.parse(localStorage.getItem(draftKey(id)) || 'null');
    if (!d) return empty;
    // an older draft was only the answers
    if (!('answers' in d)) return { ...empty, answers: d as Record<string, string> };
    return { ...empty, ...d };
  } catch { return empty; }
}
const clock = (s: number) => `${String(Math.floor(s / 60)).padStart(2, '0')}:${String(s % 60).padStart(2, '0')}`;
const errorText = (e: unknown, fallback: string) => (e instanceof Error ? e.message : fallback);

/** A practice round (`practice`) is the same screen as a real test, but it is built from questions the student already met,
 *  nothing is read from or saved to the server, and the result is shown once and closed. */
const INSTRUCTIONS = [
  'The test opens in full screen. Stay on this page until you submit.',
  'Choose an option for each question. Tap it again to clear it. Keys 1-4 choose an option; the arrow keys move between questions.',
  'Use Mark for review & next for questions you want to come back to. The palette shows answered, not answered, not visited and marked questions.',
  'The time spent on every question is counted. Do not switch to another tab: time is not counted while the page is hidden.',
  'Your answers are saved on this device as you go. If the page is refreshed, you carry on from where you were.',
  'The test is submitted by itself when the time is over. You can also submit earlier with the Submit button.',
  'Pressing Back asks whether you want to submit. You cannot change your answers after submitting.',
];

/** The test has not opened yet: its details, the instructions, and a countdown. It opens by itself when the time comes. */
function Waiting({ detail, onOpen, onBack, backLabel }: { detail: Detail; onOpen: () => void; onBack: () => void; backLabel?: string }) {
  const { test } = detail;
  const opens = test.opens_at ? Date.parse(test.opens_at) : 0;
  const offset = Date.parse(detail.server_time) - Date.now();
  const left = () => Math.max(0, Math.ceil((opens - (Date.now() + offset)) / 1000));
  const [secs, setSecs] = useState(left);
  useEffect(() => {
    const id = window.setInterval(() => {
      const s = left();
      setSecs(s);
      if (s <= 0) onOpen(); // asks again every second until the server says the test is open
    }, 1000);
    return () => window.clearInterval(id);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);
  const d = Math.floor(secs / 86400), h = Math.floor((secs % 86400) / 3600), m = Math.floor((secs % 3600) / 60), s = secs % 60;
  const cell = (v: number, l: string) => <div className="min-w-[4.5rem] rounded-2xl border border-[#e6e0d6] bg-white px-3 py-3 text-center"><p className="text-3xl font-bold text-slate-900 tabular-nums">{String(v).padStart(2, '0')}</p><p className="text-[11px] font-semibold uppercase tracking-wide text-slate-500">{l}</p></div>;
  return (
    <div className="mx-auto max-w-3xl space-y-5">
      <button onClick={onBack} className="inline-flex items-center gap-2 rounded-xl border border-[#ded9cf] bg-white px-3 py-2 text-sm text-slate-700"><ArrowLeft className="h-4 w-4" /> {backLabel || 'All tests'}</button>
      <div className="rounded-3xl border border-[#e6e0d6] bg-[#fffdf8] p-6 shadow-sm">
        <h2 className="text-2xl font-bold text-slate-900">{test.title}</h2>
        <p className="mt-1 text-sm text-slate-500">{test.subject_name ? `${test.subject_name} · ` : ''}{test.duration_minutes} minutes · {test.total_marks} marks{test.question_count ? ` · ${test.question_count} questions` : ''}</p>
        <p className="mt-5 text-sm font-semibold text-slate-700">The test starts in</p>
        <div className="mt-2 flex flex-wrap gap-3" role="timer" aria-live="off">{d > 0 && cell(d, 'days')}{cell(h, 'hours')}{cell(m, 'minutes')}{cell(s, 'seconds')}</div>
        <p className="mt-2 text-xs text-slate-500">{opens ? `Opens ${new Date(opens).toLocaleString('en-IN', { dateStyle: 'medium', timeStyle: 'short' })}. ` : ''}Keep this page open. The test starts on its own.</p>
      </div>
      <div className="rounded-3xl border border-[#e6e0d6] bg-[#fffdf8] p-6 shadow-sm">
        <h3 className="text-lg font-bold text-slate-900">Instructions</h3>
        <ol className="mt-3 list-decimal space-y-2 pl-5 text-sm text-slate-700">{INSTRUCTIONS.map((t) => <li key={t}>{t}</li>)}</ol>
      </div>
    </div>
  );
}

export function TakeTest({ testId, onBack, practice, backLabel }: { testId: number; onBack: () => void; practice?: Analysis; backLabel?: string }) {
  useEffect(() => { document.body.setAttribute('data-no-refresh', '1'); return () => document.body.removeAttribute('data-no-refresh'); }, []); // a running test is never reloaded under the student
  const [detail, setDetail] = useState<Detail | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [submitted, setSubmitted] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [answers, setAnswers] = useState<Record<string, string>>({});
  const [marked, setMarked] = useState<Record<string, boolean>>({});
  const [visited, setVisited] = useState<Record<string, boolean>>({});
  const [idx, setIdx] = useState(0);
  const [elapsed, setElapsed] = useState(0);
  const [remaining, setRemaining] = useState<number | null>(null);
  const [confirming, setConfirming] = useState<false | 'submit' | 'leave'>(false);
  const [full, setFull] = useState(!!document.fullscreenElement);
  const [reloadKey, setReloadKey] = useState(0);
  const [localResult, setLocalResult] = useState<Analysis | null>(null);
  const secsRef = useRef<Record<string, number>>({});
  const submittedRef = useRef(false);

  useEffect(() => {
    if (practice) {
      setDetail({
        test: { id: testId, title: `Practice · ${practice.test.title}`, mode: 'ONLINE', subject_name: null, duration_minutes: 0, total_marks: practice.questions.reduce((a, q) => a + q.marks, 0), closes_at: null },
        server_time: new Date().toISOString(),
        questions: practice.questions.map((q) => ({
          id: q.id, question_text: q.text, option_a: q.options.A ?? '', option_b: q.options.B ?? '', option_c: q.options.C ?? '', option_d: q.options.D ?? '',
          marks: q.marks, images: q.images, option_images: q.option_images, subject_name: q.subject, chapter: q.chapter, concept: q.concept,
        })),
      });
      return;
    }
    let alive = true;
    (async () => {
      try {
        const [d, mine] = await Promise.all([
          apiFetch<Detail>(`/online-tests/${testId}/`),
          apiFetch<{ submission: { marks_obtained: number | null } | null }>(`/online-tests/${testId}/my-submission/`),
        ]);
        if (!alive) return;
        setDetail(d);
        if (d.locked) return; // not open yet: the waiting screen counts down, then asks again
        if (mine.submission) { submittedRef.current = true; setSubmitted(true); return; }
        const dr = readDraft(testId);
        secsRef.current = dr.secs;
        setAnswers(dr.answers); setMarked(dr.marked); setVisited(dr.visited); setElapsed(dr.elapsed);
        setIdx(Math.min(dr.idx, Math.max(0, d.questions.length - 1)));
      } catch (e) {
        if (alive) setErr(errorText(e, 'Could not open this test.'));
      }
    })();
    return () => { alive = false; };
  }, [testId, practice, reloadKey]);

  const running = !!detail && !detail.locked && !submitted && detail.test.mode === 'ONLINE' && detail.questions.length > 0;

  // Exam mode, like a computer-based test: the browser goes full screen, a refresh or close asks first, and the
  // browser's Back button asks whether to submit instead of leaving the test.
  useEffect(() => {
    if (!running) return;
    document.documentElement.requestFullscreen?.().catch(() => undefined); // the browser may refuse without a click, so the first tap or key press asks again
    const goFull = () => { if (!document.fullscreenElement) document.documentElement.requestFullscreen?.().catch(() => undefined); };
    window.addEventListener('pointerdown', goFull, { once: true });
    window.addEventListener('keydown', goFull, { once: true });
    const onFs = () => setFull(!!document.fullscreenElement);
    document.addEventListener('fullscreenchange', onFs);
    window.history.pushState({ cbt: 1 }, '');
    const onPop = () => { window.history.pushState({ cbt: 1 }, ''); setConfirming('leave'); };
    const onUnload = (e: BeforeUnloadEvent) => { e.preventDefault(); e.returnValue = ''; };
    window.addEventListener('popstate', onPop);
    window.addEventListener('beforeunload', onUnload);
    return () => {
      document.removeEventListener('fullscreenchange', onFs);
      window.removeEventListener('pointerdown', goFull);
      window.removeEventListener('keydown', goFull);
      window.removeEventListener('popstate', onPop);
      window.removeEventListener('beforeunload', onUnload);
      if (document.fullscreenElement) document.exitFullscreen?.().catch(() => undefined);
    };
  }, [running]);

  const qs = detail?.questions ?? [];
  const current = qs[idx];

  const save = useCallback((over: Partial<Draft> = {}) => {
    if (practice) return; // a practice round is never kept
    try {
      localStorage.setItem(draftKey(testId), JSON.stringify({ answers, marked, visited, secs: secsRef.current, idx, elapsed, ...over }));
    } catch { /* storage can be full or blocked; the answers still go to the server on submit */ }
  }, [answers, marked, visited, idx, elapsed, testId, practice]);

  // The question on screen is the one being timed. Switching questions marks the new one as seen.
  useEffect(() => {
    if (!current) return;
    setVisited((v) => (v[String(current.id)] ? v : { ...v, [String(current.id)]: true }));
  }, [current]);

  // Count the seconds: on the open question and in total. Nothing counts while the tab is hidden.
  useEffect(() => {
    if (!detail || submitted || detail.test.mode !== 'ONLINE') return;
    const id = window.setInterval(() => {
      if (document.visibilityState !== 'visible') return;
      const cur = qs[idx];
      if (cur) secsRef.current[String(cur.id)] = (secsRef.current[String(cur.id)] || 0) + 1;
      setElapsed((e) => e + 1);
    }, 1000);
    return () => window.clearInterval(id);
  }, [detail, submitted, qs, idx]);

  useEffect(() => { if (detail && !submitted && elapsed % 5 === 0) save(); }, [elapsed, detail, submitted, save]);

  const submit = useCallback(async () => {
    if (submittedRef.current) return;
    submittedRef.current = true;
    setSubmitting(true); setErr(null); setConfirming(false);
    const stats: Record<string, { secs: number; visited: boolean; marked: boolean }> = {};
    for (const q of qs) stats[String(q.id)] = { secs: secsRef.current[String(q.id)] || 0, visited: !!visited[String(q.id)], marked: !!marked[String(q.id)] };
    if (practice) {
      // marked on the screen only: score it here and show it once
      const rows = practice.questions.map((q) => {
        const given = answers[String(q.id)] || '';
        return { ...q, marked: given || '-', status: (!given ? 'skipped' : given === q.key ? 'correct' : 'wrong') as 'correct' | 'wrong' | 'skipped',
          secs: secsRef.current[String(q.id)] || 0, visited: !!visited[String(q.id)] || !!given, flagged: !!marked[String(q.id)] };
      });
      setLocalResult({ ...practice, questions: rows, marks_obtained: rows.reduce((a, q) => a + (q.status === 'correct' ? q.marks : 0), 0), time_used_secs: rows.reduce((a, q) => a + q.secs, 0) });
      setSubmitted(true); setSubmitting(false);
      return;
    }
    try {
      await apiFetch(`/online-tests/${testId}/submit/`, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ answers, stats }) });
      try { localStorage.removeItem(draftKey(testId)); } catch { /* nothing to clean up */ }
      setSubmitted(true);
    } catch (e) {
      submittedRef.current = false;
      setErr(errorText(e, 'Could not submit the test.'));
    } finally { setSubmitting(false); }
  }, [answers, marked, visited, qs, testId, practice]);

  // Countdown from the server's clock, so a wrong clock on the student's device does not matter.
  useEffect(() => {
    if (!detail?.test.closes_at || submitted) return;
    const closes = Date.parse(detail.test.closes_at);
    const offset = Date.parse(detail.server_time) - Date.now();
    const tick = () => setRemaining(Math.max(0, Math.floor((closes - (Date.now() + offset)) / 1000)));
    tick();
    const id = window.setInterval(tick, 1000);
    return () => window.clearInterval(id);
  }, [detail, submitted]);
  useEffect(() => { if (remaining === 0 && !submitted) void submit(); }, [remaining, submitted, submit]);

  const go = useCallback((to: number) => { setIdx(Math.max(0, Math.min(qs.length - 1, to))); }, [qs.length]);
  const pick = useCallback((o: Option) => {
    if (!current) return;
    const key = String(current.id);
    setAnswers((a) => { const next = { ...a }; if (next[key] === o) delete next[key]; else next[key] = o; save({ answers: next }); return next; });
  }, [current, save]);

  // 1-4 choose an option, the arrow keys move between questions.
  useEffect(() => {
    if (submitted || !current) return;
    const onKey = (e: KeyboardEvent) => {
      if ((e.target as HTMLElement)?.tagName === 'INPUT' || e.metaKey || e.ctrlKey || e.altKey) return;
      if (e.key >= '1' && e.key <= '4') pick(OPTIONS[Number(e.key) - 1]!);
      else if (e.key === 'ArrowRight') go(idx + 1);
      else if (e.key === 'ArrowLeft') go(idx - 1);
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [submitted, current, pick, go, idx]);

  if (err && !detail) return <div className="space-y-4"><button onClick={onBack} className="inline-flex items-center gap-2 rounded-xl border border-[#ded9cf] bg-white px-3 py-2 text-sm text-slate-700"><ArrowLeft className="h-4 w-4" /> {backLabel || 'Back'}</button><p className="text-sm text-[#a3161b]">{err}</p></div>;
  if (!detail) return <p className="text-sm text-slate-500">Loading...</p>;
  if (submitted) return <TestAnalysis testId={testId} onBack={onBack} result={localResult ?? undefined} backLabel={backLabel} />;

  if (detail.locked) return <Waiting detail={detail} onOpen={() => setReloadKey((k) => k + 1)} onBack={onBack} backLabel={backLabel} />;

  const { test } = detail;
  if (test.mode !== 'ONLINE') return <div className="space-y-4"><button onClick={onBack} className="inline-flex items-center gap-2 rounded-xl border border-[#ded9cf] bg-white px-3 py-2 text-sm text-slate-700"><ArrowLeft className="h-4 w-4" /> {backLabel || 'All tests'}</button><p className="text-sm text-slate-500">This is an offline test. Answers are not taken here.</p></div>;
  if (!current) return (
    <div className="space-y-4">
      <button onClick={onBack} className="inline-flex items-center gap-2 rounded-xl border border-[#ded9cf] bg-white px-3 py-2 text-sm text-slate-700"><ArrowLeft className="h-4 w-4" /> {backLabel || 'All tests'}</button>
      <div className="rounded-3xl border border-[#e6e0d6] bg-[#fffdf8] p-6 shadow-sm">
        <h2 className="text-lg font-bold text-slate-900">{test.title}</h2>
        <p className="mt-1 text-sm text-slate-500">{test.subject_name ? `${test.subject_name} · ` : ''}{test.duration_minutes} min · {test.total_marks} marks</p>
        <p className="mt-4 text-sm text-slate-700">The questions for this test are not ready yet. Your teacher has not added them. Come back and open it again a little later; nothing is lost.</p>
      </div>
    </div>
  );

  const key = String(current.id);
  const has = (q: Question) => !!answers[String(q.id)];
  const state = (q: Question) => {
    const a = has(q), m = !!marked[String(q.id)];
    return a && m ? 'both' : m ? 'marked' : a ? 'answered' : visited[String(q.id)] ? 'unanswered' : 'new';
  };
  const n = (s: string) => qs.filter((q) => state(q) === s).length;
  const answeredCount = qs.filter(has).length;
  const cls: Record<string, string> = {
    answered: 'bg-[#10b981] text-white border-[#10b981]', unanswered: 'bg-[#ef4444] text-white border-[#ef4444]',
    new: 'bg-white text-slate-800 border-[#ded9cf]', marked: 'bg-[#b8862f] text-white border-[#b8862f]', both: 'bg-[#b8862f] text-white border-[#b8862f]',
  };
  const saveNext = () => go(idx + 1);
  const markNext = () => { setMarked((m) => { const next = { ...m, [key]: true }; save({ marked: next }); return next; }); go(idx + 1); };
  const clear = () => setAnswers((a) => { const next = { ...a }; delete next[key]; save({ answers: next }); return next; });
  const btn = 'rounded-xl px-3 py-2 text-sm font-semibold disabled:opacity-40 sm:px-4 sm:py-2.5';

  return createPortal(
    <div className="fixed inset-0 z-[200] flex flex-col bg-[#f7f5f1]">
      <div className="flex shrink-0 flex-wrap items-center justify-between gap-2 border-b border-[#e6e0d6] bg-[#fffdf8] px-3 py-2.5 sm:px-5 sm:py-3">
        <div className="flex min-w-0 items-center gap-3">
          <button onClick={() => setConfirming('leave')} className="rounded-xl border border-[#ded9cf] bg-white p-2 text-slate-600 hover:bg-[#fdfcfb]" title="Leave the test" aria-label="Leave the test"><ArrowLeft className="h-4 w-4" /></button>
          <div className="min-w-0"><p className="truncate text-base font-bold text-slate-900 sm:text-lg">{test.title}</p><p className="text-xs text-slate-500">{test.subject_name ? `${test.subject_name} · ` : ''}{test.duration_minutes ? `${test.duration_minutes} min · ` : ''}{test.total_marks} marks</p></div>
        </div>
        <div className="flex items-center gap-2 sm:gap-3">
          {!full && document.documentElement.requestFullscreen && <button onClick={() => void document.documentElement.requestFullscreen().catch(() => undefined)} className="rounded-xl border border-[#ded9cf] bg-white p-2 text-slate-600" title="Full screen" aria-label="Full screen"><Maximize2 className="h-4 w-4" /></button>}
          <span className="inline-flex items-center gap-2 rounded-full bg-[#f3ede1] px-3 py-1.5 text-sm text-slate-700 sm:px-4 sm:py-2"><Clock className="h-4 w-4" /><b className="text-lg text-slate-900">{clock(elapsed)}</b> spent{remaining !== null && <span className="ml-2 border-l border-[#d8cfb9] pl-3"><b className={remaining < 300 ? 'text-red-600' : 'text-slate-900'}>{clock(remaining)}</b> left</span>}</span>
          <button onClick={() => setConfirming('submit')} disabled={submitting} className="rounded-xl bg-[#1c1a14] px-4 py-2 sm:px-5 sm:py-2.5 text-sm font-bold text-[#e8c77a] disabled:opacity-50">{submitting ? 'Submitting…' : 'Submit'}</button>
        </div>
      </div>

      <div className="min-h-0 flex-1 overflow-y-auto p-3 sm:p-5">
      <div className="mx-auto max-w-7xl space-y-4">
      {err && <p className="text-sm text-[#a3161b]">{err}</p>}

      <div className="grid items-start gap-4 lg:grid-cols-[1fr_22rem]">
        <div className="rounded-3xl border border-[#e6e0d6] bg-[#fffdf8] p-4 shadow-sm sm:p-6">
          <div className="flex flex-wrap items-center gap-2">
            <h2 className="text-xl font-bold text-slate-900 sm:text-2xl">Question {idx + 1}</h2>
            <span className="text-slate-500">of {qs.length}</span>
            {current.subject_name && <span className="rounded-lg bg-[#fdf1d6] px-2.5 py-1 text-xs font-semibold text-[#b45309]">{current.subject_name}</span>}
            <span className="rounded-lg bg-[#efe9dc] px-2.5 py-1 text-xs font-semibold text-slate-700">+{current.marks}</span>
            {marked[key] && <span className="rounded-lg bg-[#f6e7c3] px-2.5 py-1 text-xs font-semibold text-[#8a5a1f]">Marked for review</span>}
          </div>
          <RichText className="mt-5 text-base text-slate-900 sm:text-[1.15rem]" text={current.question_text} images={current.images} />
          <div className="mt-6 space-y-3">
            {OPTIONS.map((o, i) => {
              const on = answers[key] === o;
              return (
                <button key={o} type="button" onClick={() => pick(o)} aria-pressed={on} className={`flex w-full items-center gap-4 rounded-2xl border px-4 py-3.5 text-left transition ${on ? 'border-[#b8862f] bg-[#fdf6e4] ring-1 ring-[#b8862f]' : 'border-[#e6e0d6] bg-white hover:border-[#c9a24a]'}`}>
                  <span className={`flex h-10 w-10 shrink-0 items-center justify-center rounded-full text-sm font-bold ${on ? 'bg-[#b8862f] text-white' : 'bg-[#efe9dc] text-slate-800'}`}>{o}</span>
                  <RichText className="flex-1 text-slate-900" text={current[`option_${o.toLowerCase()}` as 'option_a']} images={current.option_images?.[i] || []} />
                  <span className="text-xs text-slate-400">{i + 1}</span>
                </button>
              );
            })}
          </div>
          <p className="mt-6 text-xs text-slate-500">Tip: press 1-4 to choose an option, and the arrow keys to move between questions.</p>
        </div>

        <aside className="rounded-3xl border border-[#e6e0d6] bg-[#fffdf8] p-4 shadow-sm sm:p-5 lg:sticky lg:top-0">
          <h3 className="text-lg font-bold text-slate-900">Question palette</h3>
          <div className="mt-4 grid grid-cols-5 gap-2 sm:grid-cols-8 sm:gap-2.5 lg:grid-cols-5">
            {qs.map((q, i) => {
              const s = state(q);
              return (
                <button key={q.id} onClick={() => go(i)} aria-label={`Question ${i + 1}`} aria-current={i === idx} className={`relative h-11 rounded-xl border text-sm font-bold ${cls[s]} ${i === idx ? 'ring-2 ring-offset-2 ring-[#a3161b]' : ''}`}>
                  {i + 1}
                  {s === 'both' && <i className="absolute -right-1 -top-1 h-3 w-3 rounded-full border-2 border-white bg-[#10b981]" />}
                </button>
              );
            })}
          </div>
          <ul className="mt-5 space-y-2 text-sm text-slate-700">
            {([['answered', 'Answered', 'bg-[#10b981] text-white'], ['unanswered', 'Not answered', 'bg-[#ef4444] text-white'], ['new', 'Not visited', 'border border-[#ded9cf] bg-white'], ['marked', 'Marked for review', 'bg-[#b8862f] text-white'], ['both', 'Answered & marked', 'bg-[#b8862f] text-white']] as const).map(([k, label, c]) => (
              <li key={k} className="flex items-center gap-3"><span className={`flex h-6 min-w-6 items-center justify-center rounded-md px-1 text-xs font-bold ${c}`}>{n(k)}</span>{label}</li>
            ))}
          </ul>
        </aside>
      </div>

      </div>
      </div>

      <div className="flex shrink-0 flex-wrap items-center justify-between gap-2 border-t border-[#e6e0d6] bg-[#fffdf8] px-3 py-2.5 sm:px-5 sm:py-3">
        <div className="flex gap-2">
          <button onClick={() => go(idx - 1)} disabled={idx === 0} className={`${btn} border border-[#e6e0d6] bg-white text-slate-700`}>← Previous</button>
          <button onClick={clear} disabled={!answers[key]} className={`${btn} text-slate-600`}>Clear</button>
        </div>
        <div className="flex gap-2">
          <button onClick={markNext} className={`${btn} border border-[#c9a24a] bg-white text-[#8a5a1f]`}>Mark for review &amp; next</button>
          <button onClick={saveNext} className={`${btn} bg-[#1c1a14] text-[#e8c77a]`}>{idx + 1 < qs.length ? 'Save & next' : 'Save'}</button>
        </div>
      </div>

      {confirming && (
        <div className="fixed inset-0 z-[210] flex items-center justify-center bg-black/50 p-4" onClick={() => setConfirming(false)}>
          <div className="w-full max-w-sm rounded-3xl bg-white p-6 shadow-xl" onClick={(e) => e.stopPropagation()} role="dialog" aria-label="Submit the test">
            <h3 className="text-lg font-bold text-slate-900">{confirming === 'leave' ? 'Leave the test?' : 'Submit your test?'}</h3>
            <p className="mt-2 text-sm text-slate-600">{answeredCount} of {qs.length} answered{n('marked') + n('both') ? `, ${n('marked') + n('both')} marked for review` : ''}. {confirming === 'leave' ? 'Do you want to submit it now? ' : ''}You cannot change your answers after submitting.</p>
            <div className="mt-5 flex justify-end gap-2">
              <button onClick={() => setConfirming(false)} className={`${btn} border border-[#e6e0d6] text-slate-700`}>Keep going</button>
              {practice && confirming === 'leave' && <button onClick={onBack} className={`${btn} text-slate-600`}>Close</button>}
              <button onClick={() => void submit()} className={`${btn} bg-[#1c1a14] text-[#e8c77a]`}>Submit</button>
            </div>
          </div>
        </div>
      )}
    </div>,
    document.body,
  );
}
