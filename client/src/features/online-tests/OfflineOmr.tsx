// Offline test: bring in the question paper's answer key, hand out the OMR sheet, scan the filled sheets and grade them.
// Graded sheets become submissions, so the usual analysis (correct / wrong / skipped, subject and concept) works on them.
import { useCallback, useEffect, useRef, useState } from 'react';
import { API_BASE, apiFetch } from '../../services/api';
import { importable } from './PaperPicker';

type Sheet = {
  id: number; file_name: string; exam: string; status: 'QUEUED' | 'SCANNING' | 'READ' | 'FAILED'; error: string;
  roll_number: string; series: string; student_id: number | null; student_name: string; graded: boolean; marked: number;
};
type Stu = { id: number; name: string; register_number: string; roll_number: number };
type Info = { sheets: Sheet[]; exam: string; question_count: number; students: Stu[] };

const card = 'rounded-2xl border border-[#ded9cf] bg-white p-5 shadow-sm';
const btnGold = 'inline-flex items-center gap-2 rounded-xl bg-[#c28535] px-4 py-2 text-sm font-semibold text-white hover:opacity-90 disabled:opacity-50';
const btnGhost = 'inline-flex items-center gap-2 rounded-xl border border-[#ded9cf] bg-white px-3 py-2 text-sm text-slate-700 hover:bg-[#fdfcfb] disabled:opacity-50';
const EXAMS = [['neet', 'NEET'], ['kcet', 'KCET'], ['jee', 'JEE']] as const;

const errText = (e: unknown, f: string) => (e instanceof Error ? e.message : f);

/** Loads the paper's questions and answers into the test the first time an offline test made from a paper is opened. */
export function useAnswerKey(testId: number, paperId: string | undefined, hasQuestions: boolean, reload: () => Promise<void>) {
  const [state, setState] = useState<'idle' | 'loading' | 'error'>('idle');
  const [msg, setMsg] = useState('');
  const started = useRef(false);
  const run = useCallback(async () => {
    if (!paperId) return;
    setState('loading');
    setMsg('');
    try {
      const { fit, skipped } = await importable(paperId);
      if (!fit.length) throw new Error('This question paper has no single-answer (A-D) questions to mark an OMR sheet against.');
      for (const q of fit) {
        await apiFetch(`/online-tests/${testId}/questions/`, {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({
            question_text: q.text, option_a: q.options[0], option_b: q.options[1], option_c: q.options[2], option_d: q.options[3],
            correct_option: q.answer, marks: q.marks, images: q.images, option_images: q.optionImages, subject_name: q.subject,
            chapter: q.chapter, concept: q.concept, solution: q.solution, solution_images: q.solutionImages,
          }),
        });
      }
      if (skipped) setMsg(`${skipped} question${skipped === 1 ? '' : 's'} left out (not single-answer A-D).`);
      await reload();
      setState('idle');
    } catch (e) {
      setState('error');
      setMsg(errText(e, 'Could not load the question paper.'));
    }
  }, [paperId, testId, reload]);
  useEffect(() => {
    if (!started.current && paperId && !hasQuestions) {
      started.current = true;
      void run();
    }
  }, [paperId, hasQuestions, run]);
  return { state, msg, retry: run };
}

export function OmrEvaluator({ testId, testTitle, onGraded }: { testId: number; testTitle: string; onGraded: () => void }) {
  const [info, setInfo] = useState<Info | null>(null);
  const [exam, setExam] = useState<string>('');
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState('');
  const gradedCount = useRef(0);

  const load = useCallback(async () => {
    const d = await apiFetch<Info>(`/online-tests/${testId}/omr/`);
    setInfo(d);
    setExam((cur) => cur || d.exam);
    const n = d.sheets.filter((s) => s.graded).length;
    if (n !== gradedCount.current) {
      gradedCount.current = n;
      onGraded();
    }
  }, [testId, onGraded]);

  useEffect(() => { load().catch((e) => setErr(errText(e, 'Could not load the sheets.'))); }, [load]);
  const working = !!info?.sheets.some((s) => s.status === 'QUEUED' || s.status === 'SCANNING');
  useEffect(() => {
    if (!working) return;
    const t = setInterval(() => { load().catch(() => undefined); }, 3000);
    return () => clearInterval(t);
  }, [working, load]);

  const upload = async (files: FileList | null) => {
    if (!files?.length) return;
    setBusy(true);
    setErr('');
    try {
      const fd = new FormData();
      for (const f of Array.from(files)) fd.append('files', f);
      fd.append('exam', exam || 'neet');
      await apiFetch(`/online-tests/${testId}/omr/`, { method: 'POST', body: fd });
      await load();
    } catch (e) {
      setErr(errText(e, 'The sheets could not be uploaded.'));
    } finally {
      setBusy(false);
    }
  };

  const blank = async () => {
    setErr('');
    try {
      const res = await fetch(`${API_BASE}/online-tests/omr/blank/${exam || 'neet'}/`, { credentials: 'include' });
      if (!res.ok) throw new Error('The blank sheet could not be downloaded.');
      const url = URL.createObjectURL(await res.blob());
      const a = document.createElement('a');
      a.href = url;
      a.download = `${(exam || 'neet').toUpperCase()} OMR sheet.png`;
      a.click();
      setTimeout(() => URL.revokeObjectURL(url), 5000);
    } catch (e) {
      setErr(errText(e, 'The blank sheet could not be downloaded.'));
    }
  };

  const assign = async (sheetId: number, studentId: string) => {
    if (!studentId) return;
    setErr('');
    try {
      await apiFetch(`/online-tests/${testId}/omr/${sheetId}/`, { method: 'PATCH', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ student_id: Number(studentId) }) });
      await load();
    } catch (e) {
      setErr(errText(e, 'Could not assign the student.'));
    }
  };

  const remove = async (sheetId: number) => {
    if (!window.confirm('Remove this sheet? Marks already given from it stay.')) return;
    await apiFetch(`/online-tests/${testId}/omr/${sheetId}/`, { method: 'DELETE' }).catch(() => undefined);
    await load().catch(() => undefined);
  };

  const sheets = info?.sheets ?? [];
  const waiting = sheets.filter((s) => s.status === 'READ' && !s.graded).length;

  return (
    <div className={card}>
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h3 className="font-semibold text-slate-900">OMR evaluator</h3>
          <p className="text-sm text-slate-500">Scan the filled sheets of “{testTitle}”. Each sheet is read, matched to the student by the register number on it, and marked against the answer key.</p>
        </div>
        <label className="text-sm text-slate-700">
          Sheet layout{' '}
          <select value={exam} onChange={(e) => setExam(e.target.value)} className="ml-1 rounded-xl border border-[#ded9cf] bg-white px-2 py-1.5 text-sm">
            {EXAMS.map(([v, l]) => <option key={v} value={v}>{l}</option>)}
          </select>
        </label>
      </div>

      <div className="mt-4 flex flex-wrap items-center gap-2">
        <label className={`${btnGold} cursor-pointer ${busy || !info?.question_count ? 'pointer-events-none opacity-50' : ''}`}>
          {busy ? 'Uploading...' : 'Scan filled sheets'}
          <input type="file" accept="image/*" multiple className="hidden" disabled={busy || !info?.question_count} onChange={(e) => { void upload(e.target.files); e.target.value = ''; }} />
        </label>
        <button onClick={() => void blank()} className={btnGhost}>Download blank OMR sheet</button>
        <span className="text-xs text-slate-500">Use a flat, well-lit photo or scan (JPG or PNG). Several sheets can be chosen at once.</span>
      </div>
      {!info?.question_count && info && <p className="mt-3 text-sm text-slate-500">The answer key is loading from the question paper...</p>}
      {err && <p className="mt-3 text-sm text-[#a3161b]">{err}</p>}
      {working && <p className="mt-3 text-sm text-slate-600">Reading sheets... each one can take about a minute. You can leave this page open or come back.</p>}
      {waiting > 0 && <p className="mt-3 text-sm text-[#8a5a1f]">{waiting} sheet{waiting === 1 ? '' : 's'} read but not matched to a student. Pick the student below to mark it.</p>}

      {sheets.length > 0 && (
        <div className="mt-4 overflow-x-auto">
          <table className="w-full text-sm">
            <thead className="text-left text-slate-500">
              <tr><th className="py-2">Sheet</th><th className="py-2">Status</th><th className="py-2">Register no. read</th><th className="py-2">Series</th><th className="py-2">Answered</th><th className="py-2">Student</th><th /></tr>
            </thead>
            <tbody>
              {sheets.map((s) => (
                <tr key={s.id} className="border-t border-[#ded9cf] align-top">
                  <td className="py-2 max-w-[160px] truncate" title={s.file_name}>{s.file_name}</td>
                  <td className="py-2">
                    {s.status === 'FAILED' ? <span className="text-[#a3161b]" title={s.error}>Could not read</span>
                      : s.status === 'READ' ? (s.graded ? <span className="font-semibold text-emerald-700">Marked</span> : <span className="text-[#8a5a1f]">Needs student</span>)
                        : <span className="text-slate-500">{s.status === 'SCANNING' ? 'Reading...' : 'Waiting...'}</span>}
                    {s.status === 'FAILED' && <div className="max-w-[220px] text-xs text-slate-500">{s.error}</div>}
                  </td>
                  <td className="py-2 font-mono">{s.roll_number || '—'}</td>
                  <td className="py-2">{s.series || '—'}</td>
                  <td className="py-2">{s.status === 'READ' ? s.marked : '—'}</td>
                  <td className="py-2">
                    {s.status === 'READ' ? (
                      <select value={s.student_id ?? ''} onChange={(e) => void assign(s.id, e.target.value)} className="max-w-[220px] rounded-lg border border-[#ded9cf] bg-white px-2 py-1 text-xs">
                        <option value="">Choose student...</option>
                        {info?.students.map((st) => <option key={st.id} value={st.id}>{st.name}{st.register_number ? ` (${st.register_number})` : ''}</option>)}
                      </select>
                    ) : '—'}
                  </td>
                  <td className="py-2 text-right"><button onClick={() => void remove(s.id)} className="text-xs text-slate-400 hover:text-[#a3161b]">Remove</button></td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}
