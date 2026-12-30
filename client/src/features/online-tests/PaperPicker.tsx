// On a test: pick one of the teacher's question papers (Question Paper Generator > My papers) and bring its
// multiple-choice questions into the test.
import { useEffect, useState } from 'react';
import { apiFetch } from '../../services/api';
import '../qpaper/erpConfig';
import { api, apiUrl } from '../qpaper/api/client';
import type { PaperListItem } from '../qpaper/api/types';

const btnGold =
  'inline-flex items-center gap-2 rounded-xl bg-[#c28535] px-4 py-2 text-sm font-semibold text-white hover:opacity-90 disabled:opacity-50';

/** Questions of a paper in paper order: only single-answer questions with four options and an A-D answer fit a test. */
/** Make the paper's question-paper PDF and save it to the computer. */
export async function downloadPaperPdf(paperId: string, name: string) {
  let job = await api.startPdf(paperId, 'paper');
  for (let i = 0; i < 180 && (job.status === 'queued' || job.status === 'running'); i++) {
    await new Promise((r) => setTimeout(r, 1000));
    job = await api.pdfJob(job.id);
  }
  if (job.status !== 'done' || !job.file_url) throw new Error(job.error || 'The PDF could not be made.');
  const a = document.createElement('a');
  a.href = apiUrl(job.file_url);
  a.download = `${name} - Question paper.pdf`;
  a.target = '_blank';
  a.rel = 'noopener';
  a.click();
}

export async function importable(paperId: string) {
  const paper = await api.paper(paperId);
  const fit: { text: string; options: string[]; optionImages: string[][]; answer: string; marks: number; images: string[]; subject: string; chapter: string; concept: string; solution: string; solutionImages: string[] }[] = [];
  let skipped = 0;
  for (const sub of paper.structure.subjects) {
    for (const sec of sub.sections) {
      for (const key of paper.slots[sec.id] ?? []) {
        const q = key ? paper.questions[key] : null;
        if (!q) continue;
        const letter = /^[A-D]$/.test(q.answer) ? q.answer : '';
        if (sec.type === 'single' && q.kind === 'single' && q.options.length === 4 && letter && q.text.trim()) {
          fit.push({
            text: q.text,
            // an option that is only a picture is written as its first picture
            options: q.options.map((o) => o.text.trim() || (o.images?.length ? '[[img:0]]' : '')),
            optionImages: q.options.map((o) => o.images || []),
            answer: letter, marks: sec.marking.full || 1, images: q.images || [], subject: sub.name, chapter: q.chapter || '', concept: q.topic || '',
            solution: q.solution || '', solutionImages: q.solutionImages || [],
          });
        } else {
          skipped += 1;
        }
      }
    }
  }
  return { fit, skipped };
}

export function PaperPicker({ testId, onImported, onOpenPapers }: { testId: number; onImported: () => void; onOpenPapers?: () => void }) {
  const [papers, setPapers] = useState<PaperListItem[] | null>(null);
  const [busy, setBusy] = useState<string | null>(null);
  const [msg, setMsg] = useState<{ ok: boolean; text: string } | null>(null);

  useEffect(() => {
    api.papers().then((all) => setPapers(all.filter((p) => p.percent >= 100))).catch((e) => {
      setPapers([]);
      setMsg({ ok: false, text: e instanceof Error ? e.message : 'Could not load your question papers.' });
    });
  }, []);

  const use = async (p: PaperListItem) => {
    setBusy(p.id);
    setMsg(null);
    try {
      const { fit, skipped } = await importable(p.id);
      if (!fit.length) {
        setMsg({ ok: false, text: `“${p.name}” has no multiple-choice questions (A-D) to bring in yet.` });
        return;
      }
      for (const q of fit) {
        await apiFetch(`/online-tests/${testId}/questions/`, {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({
            question_text: q.text,
            option_a: q.options[0],
            option_b: q.options[1],
            option_c: q.options[2],
            option_d: q.options[3],
            correct_option: q.answer,
            marks: q.marks,
            images: q.images,
            option_images: q.optionImages,
            subject_name: q.subject,
            chapter: q.chapter,
            concept: q.concept,
            solution: q.solution,
            solution_images: q.solutionImages,
          }),
        });
      }
      setMsg({
        ok: true,
        text: `Added ${fit.length} question${fit.length === 1 ? '' : 's'} from “${p.name}”.` +
          (skipped ? ` ${skipped} other question${skipped === 1 ? ' was' : 's were'} left out (not single-answer A-D).` : ''),
      });
      onImported();
    } catch (e) {
      setMsg({ ok: false, text: e instanceof Error ? e.message : 'Could not add the questions.' });
    } finally {
      setBusy(null);
    }
  };

  return (
    <div className="mb-5 rounded-xl border border-[#ded9cf] bg-[#fdfcfb] p-4">
      <div className="mb-2 flex flex-wrap items-center justify-between gap-2">
        <h4 className="font-semibold text-slate-900">Use a question paper</h4>
        {onOpenPapers && (
          <button type="button" onClick={onOpenPapers} className="text-sm font-semibold text-[#a3161b] hover:underline">
            Open Question Paper Generator
          </button>
        )}
      </div>
      <p className="mb-3 text-xs text-slate-500">Pick one of your papers (My papers) to bring its questions into this test.</p>
      {papers === null ? (
        <p className="text-sm text-slate-500">Loading your papers...</p>
      ) : papers.length === 0 ? (
        <p className="text-sm text-slate-500">No finished papers yet. A paper shows here once all its questions are chosen (100% complete).</p>
      ) : (
        <ul className="space-y-2">
          {papers.map((p) => (
            <li key={p.id} className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-[#ded9cf] bg-white px-3 py-2">
              <div>
                <p className="text-sm font-semibold text-slate-900">{p.name}</p>
                <p className="text-xs text-slate-500">{p.exam_label} • {p.question_count} questions • {p.percent}% complete</p>
              </div>
              <button type="button" disabled={busy !== null} onClick={() => use(p)} className={btnGold}>
                {busy === p.id ? 'Adding...' : 'Use this paper'}
              </button>
            </li>
          ))}
        </ul>
      )}
      {msg && <p className={`mt-3 text-sm ${msg.ok ? 'text-emerald-700' : 'text-[#a3161b]'}`}>{msg.text}</p>}
    </div>
  );
}
