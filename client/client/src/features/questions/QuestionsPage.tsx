import { useEffect, useState, type CSSProperties } from 'react';
import { ArrowLeft, Copy, Eye, Layers, List, MessageSquare, PlusCircle, Table2, Tag, type LucideIcon } from 'lucide-react';
import { apiFetch } from '../../services/api';

type Subject = { id: number; name: string };
type QType = 'MCQ_SINGLE' | 'MCQ_MULTI' | 'NUMERICAL' | 'SUBJECTIVE';
type Question = {
  id: number; subject: number; subject_name: string; chapter: string; topic: string;
  qtype: QType; text: string; options: { text: string }[]; answers: number[];
  numeric_answer: string; solution: string; table_latex: string;
};

const TYPE_LABEL: Record<QType, string> = {
  MCQ_SINGLE: 'MCQ (single correct)',
  MCQ_MULTI: 'MCQ (one or more correct)',
  NUMERICAL: 'Numerical',
  SUBJECTIVE: 'Subjective',
};
const TABS = ['View', 'New', 'Documents', 'Papers', 'Syllabus', 'Tagging', 'Table'] as const;
type Tab = (typeof TABS)[number];
const NEXT_STAGE = new Set<Tab>(['Documents', 'Papers', 'Tagging']);
const ICONS: Record<Tab, LucideIcon> = { View: Eye, New: PlusCircle, Documents: Layers, Papers: Copy, Syllabus: List, Tagging: Tag, Table: Table2 };

const inputCls =
  'w-full rounded-xl border border-[#ded9cf] bg-[#f8f9fb] px-3 py-2 text-sm outline-none transition focus:border-[#a3161b] focus:ring-2 focus:ring-[#a3161b]/15';
const labelCls = 'mb-1 block text-xs font-semibold text-slate-600';
const cardCls = 'rounded-2xl border border-[#ded9cf] bg-white p-5 shadow-sm';

// The API may return a plain list or a paginated {results: [...]}.
function listOf<T>(r: unknown): T[] {
  if (Array.isArray(r)) return r as T[];
  if (r && typeof r === 'object' && 'results' in r) return (r as { results: T[] }).results;
  return [];
}
const errText = (e: unknown) => (e instanceof Error ? e.message : 'Something went wrong. Please try again.');

function useSubjects() {
  const [subjects, setSubjects] = useState<Subject[]>([]);
  const [error, setError] = useState('');
  useEffect(() => {
    apiFetch<unknown>('/academics/subjects')
      .then((r) => setSubjects(listOf<Subject>(r)))
      .catch((e) => setError(errText(e)));
  }, []);
  return { subjects, error };
}

export function QuestionsPage() {
  const [tab, setTab] = useState<Tab>('View');
  return (
    <div className="mx-auto max-w-6xl space-y-5">
      <div className="flex items-center gap-4">
        <button
          onClick={() => window.history.back()}
          aria-label="Back"
          className="press flex h-11 w-11 items-center justify-center rounded-full border border-[#ded9cf] bg-white text-slate-700 shadow-sm transition hover:border-[#a3161b]/40"
        >
          <ArrowLeft className="h-4 w-4" />
        </button>
        <div>
          <h1 className="font-heading text-xl font-bold text-slate-900">Questions</h1>
          <p className="text-xs text-slate-500">Manchester PU College • Question bank, documents and papers</p>
        </div>
      </div>
      <div className="inline-flex flex-wrap gap-1 rounded-full bg-[#eceef3] p-1">
        {TABS.map((t) => {
          const Icon = ICONS[t];
          return (
            <button
              key={t}
              onClick={() => setTab(t)}
              className={`press inline-flex items-center gap-1.5 rounded-full px-3.5 py-1.5 text-xs font-semibold transition-all duration-150 ${
                tab === t ? 'bg-white text-[#a3161b] shadow-sm' : 'text-slate-600 hover:text-slate-900'
              }`}
            >
              <Icon className="h-3.5 w-3.5" />
              {t}
            </button>
          );
        })}
      </div>
      <div key={tab} className="mt-reveal">
        {tab === 'View' && <ViewTab />}
        {tab === 'Syllabus' && <SyllabusTab />}
      {tab === 'New' && <NewTab onSaved={() => setTab('View')} />}
      {tab === 'Table' && <TableTab />}
      {NEXT_STAGE.has(tab) && (
        <div className="rounded-2xl border border-dashed border-[#ded9cf] bg-white p-10 text-center text-sm text-slate-500">
          {tab} is the next stage of this module.
        </div>
      )}
      </div>
    </div>
  );
}

function ViewTab() {
  const [subject, setSubject] = useState('');
  const [chapters, setChapters] = useState<ChapterOpt[]>([]);
  const [chapterValue, setChapterValue] = useState('');
  const [topic, setTopic] = useState('');
  const [items, setItems] = useState<BankQuestion[]>([]);
  const [savedCount, setSavedCount] = useState(0);
  const [busy, setBusy] = useState(false);
  const [loaded, setLoaded] = useState(false);
  const [error, setError] = useState('');

  const current = chapters.find((c) => c.value === chapterValue);

  useEffect(() => {
    setChapters([]);
    setChapterValue('');
    setTopic('');
    setItems([]);
    setLoaded(false);
    setError('');
    if (!subject) return;
    let live = true;
    apiFetch<BankSyllabus>(`/questions/bank/syllabus/?subject=${encodeURIComponent(subject)}`)
      .then((r) => {
        if (!live) return;
        setChapters(
          r.classes.flatMap((c) =>
            c.chapters.map((ch) => ({
              value: `${ch.bank}|${ch.chapter}`,
              label: `${ch.chapter} (Class ${c.klass})`,
              bank: ch.bank,
              chapter: ch.chapter,
              topics: ch.topics,
            })),
          ),
        );
      })
      .catch((e) => live && setError(errText(e)));
    apiFetch<unknown>(`/questions/?subject=${encodeURIComponent(subject)}`)
      .then((r) => live && setSavedCount(listOf<BankQuestion>(r).length))
      .catch(() => live && setSavedCount(0));
    return () => {
      live = false;
    };
  }, [subject]);

  const load = () => {
    if (!current) return;
    setBusy(true);
    setError('');
    setLoaded(false);
    apiFetch<unknown>(`/questions/bank/questions/?bank=${current.bank}&chapter=${encodeURIComponent(current.chapter)}`)
      .then((r) => {
        const all = listOf<BankQuestion>(r);
        setItems(topic ? all.filter((q) => q.topic === topic) : all);
        setLoaded(true);
      })
      .catch((e) => setError(errText(e)))
      .finally(() => setBusy(false));
  };

  return (
    <div className="rounded-2xl border border-[#ded9cf] bg-white p-5 shadow-sm">
      <div className="mb-4 flex items-center justify-between">
        <div className="flex items-center gap-2.5">
          <span className="h-4 w-4 rounded-full border-[3px] border-[#c28535]" />
          <h2 className="text-xs font-bold uppercase tracking-wider text-slate-700">College questions</h2>
        </div>
        <span className="inline-flex items-center gap-1.5 rounded-full border border-[#ded9cf] bg-white px-3 py-1 text-[11px] font-bold uppercase tracking-wide text-slate-700">
          <MessageSquare className="h-3.5 w-3.5" />
          Saved questions ({savedCount})
        </span>
      </div>

      <label className={labelCls}>Select subject</label>
      <select className={inputCls} value={subject} onChange={(e) => setSubject(e.target.value)}>
        <option value="">Select subject</option>
        {SUBJECTS.map((s) => (
          <option key={s} value={s}>{s}</option>
        ))}
      </select>

      <div className="mt-4 grid gap-4 md:grid-cols-2">
        <div>
          <label className={labelCls}>Select chapter <span className="text-[#a3161b]">*</span></label>
          <select
            className={inputCls}
            value={chapterValue}
            disabled={!subject}
            onChange={(e) => {
              setChapterValue(e.target.value);
              setTopic('');
              setLoaded(false);
            }}
          >
            <option value="">{subject ? 'Select chapter' : 'Please select subject first'}</option>
            {chapters.map((c) => (
              <option key={c.value} value={c.value}>{c.label}</option>
            ))}
          </select>
        </div>
        <div>
          <label className={labelCls}>Select topic <span className="text-[#a3161b]">*</span></label>
          <select className={inputCls} value={topic} disabled={!chapterValue} onChange={(e) => setTopic(e.target.value)}>
            <option value="">{chapterValue ? 'All topics' : 'Please select chapter first'}</option>
            {(current?.topics ?? []).map((t) => (
              <option key={t.topic} value={t.topic}>{t.topic} ({t.count})</option>
            ))}
          </select>
        </div>
      </div>

      <div className="mt-5 border-t border-[#ded9cf] pt-4">
        <button
          onClick={load}
          disabled={!chapterValue || busy}
          className="press rounded-xl bg-[#c28535] px-5 py-2 text-sm font-semibold text-white shadow transition hover:bg-[#a66b27] disabled:opacity-50"
        >
          {busy ? 'Loading…' : 'Load questions'}
        </button>
      </div>

      {error && <p className="mt-4 rounded-xl bg-red-50 px-3 py-2 text-sm text-red-700">{error}</p>}
      {!subject && <p className="mt-4 text-sm text-slate-500">Choose a subject, then a chapter and topic, to see the college questions.</p>}
      {loaded && items.length === 0 && <p className="mt-4 text-sm text-slate-500">No questions for this selection.</p>}
      <div className="mt-4 space-y-3">
        {items.map((q, i) => (
          <div key={q.id} className="mt-pop rounded-xl border border-[#ded9cf] p-4" style={{ ['--i' as string]: i } as CSSProperties}>
            <div className="mb-1 flex flex-wrap gap-2 text-[11px] font-semibold text-slate-500">
              <span className="rounded-full bg-slate-100 px-2 py-0.5">{q.chapter}</span>
              {q.topic && <span className="rounded-full bg-slate-100 px-2 py-0.5">{q.topic}</span>}
              {q.q_type && <span className="rounded-full bg-[#fff6f4] px-2 py-0.5 text-[#a3161b]">{q.q_type}</span>}
            </div>
            <p className="whitespace-pre-wrap text-sm text-slate-800">{q.text}</p>
          </div>
        ))}
      </div>
    </div>
  );
}

type ChapterOpt = { value: string; label: string; bank: string; chapter: string; topics: BankTopic[] };

type Draft = {
  destination: string; testNo: string; qtype: QType; subject: string; chapter: string; topic: string;
  level: string; track: string; text: string; options: string[]; correct: number[]; keepOrder: boolean;
  numeric: string; solution: string;
};
type Files = { question: File | null; solution: File | null; options: (File | null)[] };
const EMPTY: Draft = {
  destination: 'erp', testNo: '', qtype: 'MCQ_SINGLE', subject: '', chapter: '', topic: '', level: '', track: '',
  text: '', options: ['', '', '', ''], correct: [], keepOrder: false, numeric: '', solution: '',
};
const NO_FILES: Files = { question: null, solution: null, options: [null, null, null, null] };
const TYPE_NO: Record<QType, string> = {
  MCQ_SINGLE: '1. MCQ Question',
  MCQ_MULTI: '2. MCQ (multiple correct)',
  NUMERICAL: '3. Numerical',
  SUBJECTIVE: '4. Subjective',
};
const LEVELS = ['Easy', 'Medium', 'Hard'];

function ImageInput({ label, file, onChange }: { label: string; file: File | null; onChange: (f: File | null) => void }) {
  return (
    <div>
      <label className={labelCls}>{label}</label>
      <label className="flex cursor-pointer items-center gap-2 rounded-xl border border-[#ded9cf] bg-[#f8f9fb] px-3 py-2 text-xs text-slate-600 transition hover:border-[#a3161b]/40">
        <span className="shrink-0 rounded-lg bg-white px-2.5 py-1 font-semibold text-[#a3161b] shadow-sm">Choose File</span>
        <span className="truncate">{file ? file.name : 'No file chosen'}</span>
        <input type="file" accept="image/*" className="hidden" onChange={(e) => onChange(e.target.files?.[0] ?? null)} />
      </label>
    </div>
  );
}

function NewTab({ onSaved }: { onSaved: () => void }) {
  const { subjects, error: subjectError } = useSubjects();
  const [f, setF] = useState<Draft>(EMPTY);
  const [files, setFiles] = useState<Files>(NO_FILES);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [done, setDone] = useState('');
  const isMcq = f.qtype === 'MCQ_SINGLE' || f.qtype === 'MCQ_MULTI';
  const set = <K extends keyof Draft>(k: K, v: Draft[K]) => setF((d) => ({ ...d, [k]: v }));

  const toggleCorrect = (i: number) => {
    if (f.qtype === 'MCQ_SINGLE') return set('correct', [i]);
    set('correct', f.correct.includes(i) ? f.correct.filter((x) => x !== i) : [...f.correct, i]);
  };
  const setOption = (i: number, text: string) => set('options', f.options.map((o, j) => (j === i ? text : o)));
  const setOptionFile = (i: number, file: File | null) =>
    setFiles((x) => ({ ...x, options: x.options.map((o, j) => (j === i ? file : o)) }));

  const save = async () => {
    setError('');
    setDone('');
    if (!f.subject) return setError('Select a subject.');
    if (!f.chapter.trim()) return setError('Enter the chapter.');
    if (!f.text.trim()) return setError('Enter the question.');

    // Options left empty are not saved, so the correct-answer positions are worked out on the filled ones.
    const kept = f.options.map((text, i) => ({ text: text.trim(), i })).filter((o) => o.text);
    if (isMcq && kept.length < 2) return setError('Add at least two options.');
    const answers = isMcq ? kept.map((o, newIdx) => (f.correct.includes(o.i) ? newIdx : -1)).filter((i) => i >= 0) : [];

    setBusy(true);
    try {
      const saved = await apiFetch<{ id: number }>('/questions/', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          subject: Number(f.subject), chapter: f.chapter.trim(), topic: f.topic.trim(),
          level: f.level, track: f.track.trim(), test_question_no: f.testNo.trim(), qtype: f.qtype,
          text: f.text.trim(), options: isMcq ? kept.map((o) => ({ text: o.text })) : [], answers,
          numeric_answer: f.qtype === 'NUMERICAL' ? f.numeric.trim() : '',
          solution: f.solution.trim(), keep_option_order: f.keepOrder,
        }),
      });

      // Pictures are sent after the question exists. Option pictures use the position in the saved options.
      const form = new FormData();
      if (files.question) form.append('question_image', files.question);
      if (files.solution) form.append('solution_image', files.solution);
      kept.forEach((o, newIdx) => {
        const img = files.options[o.i];
        if (img) form.append(`option_image_${newIdx}`, img);
      });
      if (Array.from(form.keys()).length > 0) {
        await apiFetch(`/questions/${saved.id}/images/`, { method: 'POST', body: form });
      }

      setDone(`Question saved (#${saved.id}).`);
      setF((d) => ({ ...EMPTY, subject: d.subject, chapter: d.chapter, topic: d.topic, level: d.level, track: d.track }));
      setFiles(NO_FILES);
      setTimeout(onSaved, 600);
    } catch (e) {
      setError(errText(e));
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className={cardCls}>
      <div className="mb-5 flex items-center gap-2.5">
        <span className="h-4 w-4 rounded-full border-[3px] border-[#c28535]" />
        <h2 className="text-xs font-bold uppercase tracking-wider text-slate-700">New question</h2>
      </div>

      <div className="grid gap-4 md:grid-cols-2">
        <div>
          <label className={labelCls}>Add to unpublished test</label>
          <select className={inputCls} value={f.destination} onChange={(e) => set('destination', e.target.value)}>
            <option value="erp">— Only save to the ERP question bank</option>
          </select>
        </div>
        <div>
          <label className={labelCls}>Test question no.</label>
          <input className={inputCls} value={f.testNo} onChange={(e) => set('testNo', e.target.value)} placeholder="Next free number" />
        </div>
      </div>

      <div className="mt-4 grid gap-4 md:grid-cols-3">
        <div>
          <label className={labelCls}>Question type *</label>
          <select
            className={inputCls}
            value={f.qtype}
            onChange={(e) => setF((d) => ({ ...d, qtype: e.target.value as QType, correct: [] }))}
          >
            {(Object.keys(TYPE_NO) as QType[]).map((k) => (
              <option key={k} value={k}>{TYPE_NO[k]}</option>
            ))}
          </select>
        </div>
        <div>
          <label className={labelCls}>Select subject *</label>
          <select className={inputCls} value={f.subject} onChange={(e) => set('subject', e.target.value)}>
            <option value="">Select subject</option>
            {subjects.map((s) => (<option key={s.id} value={s.id}>{s.name}</option>))}
          </select>
          {subjectError && <p className="mt-1 text-xs text-red-700">{subjectError}</p>}
        </div>
        <div>
          <label className={labelCls}>Select chapter *</label>
          <input className={inputCls} value={f.chapter} onChange={(e) => set('chapter', e.target.value)} placeholder="e.g. Triangles" />
        </div>
      </div>

      <div className="mt-4 grid gap-4 md:grid-cols-3">
        <div>
          <label className={labelCls}>Select topic</label>
          <input className={inputCls} value={f.topic} onChange={(e) => set('topic', e.target.value)} placeholder="Topic" />
        </div>
        <div>
          <label className={labelCls}>Level</label>
          <select className={inputCls} value={f.level} onChange={(e) => set('level', e.target.value)}>
            <option value="">Select level</option>
            {LEVELS.map((l) => (<option key={l} value={l}>{l}</option>))}
          </select>
        </div>
        <div>
          <label className={labelCls}>Track</label>
          <input className={inputCls} value={f.track} onChange={(e) => set('track', e.target.value)} placeholder="Track" />
        </div>
      </div>

      <div className="mt-5 grid gap-4 md:grid-cols-[1fr_240px]">
        <div>
          <label className={labelCls}>Question *</label>
          <textarea rows={4} className={inputCls} value={f.text} onChange={(e) => set('text', e.target.value)} placeholder="Type the question. Use $...$ for maths." />
        </div>
        <ImageInput label="Question image(s)" file={files.question} onChange={(file) => setFiles((x) => ({ ...x, question: file }))} />
      </div>

      {isMcq && (
        <div className="mt-5 space-y-4">
          {f.options.map((opt, i) => (
            <div key={i} className="grid gap-4 md:grid-cols-[1fr_240px]">
              <div>
                <label className={labelCls}>Option {i + 1} {i < 2 && <span className="text-[#a3161b]">*</span>}</label>
                <textarea rows={2} className={inputCls} value={opt} onChange={(e) => setOption(i, e.target.value)} />
              </div>
              <ImageInput label={`Option ${i + 1} image(s)`} file={files.options[i]} onChange={(file) => setOptionFile(i, file)} />
            </div>
          ))}

          <div>
            <label className={labelCls}>Answer(s) *</label>
            <div className="flex flex-wrap gap-x-5 gap-y-2 text-xs font-semibold text-slate-600">
              {f.options.map((_, i) => (
                <label key={i} className="flex cursor-pointer items-center gap-2">
                  <input type="checkbox" checked={f.correct.includes(i)} onChange={() => toggleCorrect(i)} className="accent-[#a3161b]" />
                  Option ({i + 1})
                </label>
              ))}
            </div>
            <label className="mt-3 flex cursor-pointer items-center gap-2 text-xs text-slate-500">
              <input type="checkbox" checked={f.keepOrder} onChange={(e) => set('keepOrder', e.target.checked)} className="accent-[#a3161b]" />
              Keep option order in all sets (e.g. "All of the above")
            </label>
          </div>
        </div>
      )}

      {f.qtype === 'NUMERICAL' && (
        <div className="mt-5">
          <label className={labelCls}>Numerical answer *</label>
          <input className={inputCls} value={f.numeric} onChange={(e) => set('numeric', e.target.value)} />
        </div>
      )}

      <div className="mt-5 grid gap-4 md:grid-cols-[1fr_240px]">
        <div>
          <label className={labelCls}>Solution</label>
          <textarea rows={3} className={inputCls} value={f.solution} onChange={(e) => set('solution', e.target.value)} />
        </div>
        <ImageInput label="Solution image(s)" file={files.solution} onChange={(file) => setFiles((x) => ({ ...x, solution: file }))} />
      </div>

      {error && <p className="mt-4 rounded-xl bg-red-50 px-3 py-2 text-sm text-red-700">{error}</p>}
      {done && <p className="mt-pop mt-4 rounded-xl bg-emerald-50 px-3 py-2 text-sm text-emerald-700">{done}</p>}

      <div className="mt-6 border-t border-[#ded9cf] pt-5">
        <button
          onClick={save}
          disabled={busy}
          className="press rounded-xl bg-[#c9a25e] px-6 py-2.5 text-sm font-semibold text-white shadow transition hover:bg-[#b8914a] disabled:opacity-60"
        >
          {busy ? 'Saving…' : 'Create Question'}
        </button>
      </div>
    </div>
  );
}

function TableTab() {
  const [rows, setRows] = useState<string[][]>([['', '', ''], ['', '', '']]);
  const [header, setHeader] = useState(true);
  const [copied, setCopied] = useState(false);
  const cols = rows[0]?.length ?? 0;

  const setCell = (r: number, c: number, v: string) =>
    setRows((rs) => rs.map((row, i) => (i === r ? row.map((x, j) => (j === c ? v : x)) : row)));
  const addRow = () => setRows((rs) => [...rs, Array(cols).fill('')]);
  const addCol = () => setRows((rs) => rs.map((row) => [...row, '']));
  const removeRow = () => rows.length > 1 && setRows((rs) => rs.slice(0, -1));
  const removeCol = () => cols > 1 && setRows((rs) => rs.map((row) => row.slice(0, -1)));

  const cell = (v: string) => (v.trim() ? v : '\\,');
  const latex = `$$\\begin{array}{|${'c|'.repeat(cols)}}\\hline\n${rows
    .map((r) => r.map(cell).join(' & ') + ' \\\\ \\hline')
    .join('\n')}\n\\end{array}$$`;

  const copy = async () => {
    await navigator.clipboard.writeText(latex);
    setCopied(true);
    setTimeout(() => setCopied(false), 1500);
  };

  const btn = 'press rounded-lg border border-[#ded9cf] bg-white px-3 py-1.5 text-xs font-semibold text-slate-700 transition hover:border-[#a3161b]/40 hover:bg-[#fff6f4]';

  return (
    <div className={cardCls}>
      <h2 className="mb-4 text-xs font-bold uppercase tracking-wider text-slate-700">Tables</h2>
      <div className="overflow-x-auto rounded-xl border border-[#ded9cf]">
        <table className="w-full border-collapse text-sm">
          <tbody>
            {rows.map((row, r) => (
              <tr key={r} className={header && r === 0 ? 'bg-[#fff6f4] font-semibold' : ''}>
                {row.map((v, c) => (
                  <td key={c} className="border border-[#ded9cf] p-0">
                    <input
                      value={v}
                      onChange={(e) => setCell(r, c, e.target.value)}
                      className="w-full min-w-[110px] bg-transparent px-2 py-1.5 outline-none focus:bg-white"
                      placeholder={header && r === 0 ? `Column ${c + 1}` : ''}
                    />
                  </td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <div className="mt-3 flex flex-wrap items-center gap-2">
        <button className={btn} onClick={addRow}>Add row</button>
        <button className={btn} onClick={addCol}>Add column</button>
        <button className={btn} onClick={removeRow}>Remove row</button>
        <button className={btn} onClick={removeCol}>Remove column</button>
        <label className="ml-2 flex items-center gap-2 text-xs font-semibold text-slate-600">
          <input type="checkbox" checked={header} onChange={(e) => setHeader(e.target.checked)} className="accent-[#a3161b]" />
          First row is a header
        </label>
      </div>
      <p className="mb-1 mt-5 text-xs font-semibold text-slate-600">Text to paste into a question</p>
      <textarea readOnly rows={3} value={latex} className={inputCls + ' font-mono text-xs'} />
      <button onClick={copy} className="mt-2 press rounded-xl bg-[#a3161b] px-4 py-2 text-xs font-semibold text-white transition hover:bg-[#8c1118]">
        {copied ? 'Copied' : 'Copy table'}
      </button>
    </div>
  );
}

type BankTopic = { topic: string; count: number };
type BankChapter = { bank: string; chapter: string; count: number; topics: BankTopic[] };
type BankClass = { klass: string; configured: boolean; chapters: BankChapter[] };
type BankSyllabus = { subject: string; classes: BankClass[] };
type BankQuestion = { id: string; chapter: string; topic: string; q_type: string; text: string; options: string[]; solution: string; source: string; year: number | null };
const SUBJECTS = ['Physics', 'Chemistry', 'Mathematics', 'Biology'];
const SUBJECT_KEY: Record<string, string> = { Physics: 'PHY', Chemistry: 'CHEM', Mathematics: 'MATH', Biology: 'BIO' };

function SyllabusTab() {
  const [subject, setSubject] = useState('Physics');
  const [data, setData] = useState<BankSyllabus | null>(null);
  const [error, setError] = useState('');
  const [open, setOpen] = useState<string | null>(null);
  const [questions, setQuestions] = useState<BankQuestion[]>([]);
  const [qBusy, setQBusy] = useState(false);

  useEffect(() => {
    let live = true;
    setData(null);
    setError('');
    setOpen(null);
    apiFetch<BankSyllabus>(`/questions/bank/syllabus/?subject=${encodeURIComponent(subject)}`)
      .then((r) => live && setData(r))
      .catch((e) => live && setError(errText(e)));
    return () => {
      live = false;
    };
  }, [subject]);

  const openChapter = (bank: string, chapter: string) => {
    const key = `${bank}|${chapter}`;
    if (open === key) return setOpen(null);
    setOpen(key);
    setQuestions([]);
    setQBusy(true);
    apiFetch<unknown>(`/questions/bank/questions/?bank=${bank}&chapter=${encodeURIComponent(chapter)}`)
      .then((r) => setQuestions(listOf<BankQuestion>(r)))
      .catch((e) => setError(errText(e)))
      .finally(() => setQBusy(false));
  };

  const chapters = data?.classes.flatMap((c) => c.chapters) ?? [];
  const total = chapters.reduce((n, c) => n + c.count, 0);

  return (
    <div className="space-y-4">
      <div className="flex w-fit gap-1 rounded-full border border-[#ded9cf] bg-white p-1">
        {SUBJECTS.map((s) => (
          <button
            key={s}
            onClick={() => setSubject(s)}
            className={`press rounded-full px-4 py-1.5 text-xs font-semibold transition-all duration-150 ${
              subject === s ? 'bg-[#fff6f4] text-[#a3161b] ring-1 ring-[#a3161b]/20 shadow-sm' : 'text-slate-500 hover:text-slate-800'
            }`}
          >
            {s}
          </button>
        ))}
      </div>

      <div className={cardCls}>
        <div className="mb-4 flex items-center justify-between">
          <h2 className="text-xs font-bold uppercase tracking-wider text-slate-700">Syllabus</h2>
          {data && <span className="text-[11px] font-semibold text-slate-500">{chapters.length} CHAPTERS · {total} QUESTIONS</span>}
        </div>
        {error && <p className="mb-3 rounded-xl bg-red-50 px-3 py-2 text-sm text-red-700">{error}</p>}
        {!data && !error && <p className="text-sm text-slate-500">Loading from the question bank…</p>}

        {data?.classes.map((block) => (
          <div key={block.klass} className="mb-5">
            <h3 className="mb-2 font-heading text-sm font-semibold text-slate-800">Class {block.klass}</h3>
            {!block.configured && (
              <p className="text-sm text-slate-500">Not connected. Add DB_{SUBJECT_KEY[subject]}_{block.klass}_URL to backend/.env.</p>
            )}
            {block.configured && block.chapters.length === 0 && <p className="text-sm text-slate-500">No chapters found.</p>}
            {block.chapters.map((c, i) => {
              const key = `${c.bank}|${c.chapter}`;
              const isOpen = open === key;
              return (
                <div key={key} className="mt-pop border-t border-[#ded9cf] first:border-t-0" style={{ ['--i' as string]: i } as CSSProperties}>
                  <button
                    onClick={() => openChapter(c.bank, c.chapter)}
                    className="press flex w-full items-center justify-between gap-3 py-2.5 text-left text-sm text-slate-800 transition hover:text-[#a3161b]"
                  >
                    <span><span className="mr-2 text-slate-400">{i + 1}.</span>{c.chapter}</span>
                    <span className="shrink-0 rounded-full bg-[#fff6f4] px-2.5 py-0.5 text-[11px] font-semibold text-[#a3161b]">{c.count} Q</span>
                  </button>
                  {isOpen && (
                    <div className="mb-3 space-y-2 pl-6">
                      {qBusy && <p className="text-xs text-slate-500">Loading questions…</p>}
                      {!qBusy && questions.length === 0 && <p className="text-xs text-slate-500">No questions in this chapter.</p>}
                      {questions.map((q, j) => (
                        <div key={q.id} className="mt-pop rounded-xl border border-[#ded9cf] p-3" style={{ ['--i' as string]: j } as CSSProperties}>
                          <div className="mb-1 flex flex-wrap gap-2 text-[11px] font-semibold text-slate-500">
                            {q.topic && <span className="rounded-full bg-slate-100 px-2 py-0.5">{q.topic}</span>}
                            {q.q_type && <span className="rounded-full bg-slate-100 px-2 py-0.5">{q.q_type}</span>}
                          </div>
                          <p className="whitespace-pre-wrap text-sm text-slate-800">{q.text}</p>
                        </div>
                      ))}
                    </div>
                  )}
                </div>
              );
            })}
          </div>
        ))}
      </div>
    </div>
  );
}
