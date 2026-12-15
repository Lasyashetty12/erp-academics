import { useEffect, useState } from 'react';
import { Trash2 } from 'lucide-react';
import { apiFetch } from '../../services/api';

// Saved papers and tests live in the ERP database (/api/questions/papers/ and /tests/).
// Each one keeps a copy of its questions in `data.questions`, so later bank edits do not change it.

type QType = 'MCQ_SINGLE' | 'MCQ_MULTI' | 'NUMERICAL' | 'SUBJECTIVE';
type BankQuestion = {
  id: number;
  subject_name: string;
  chapter: string;
  qtype: QType;
  text: string;
  options: { text: string }[];
  answers: number[];
  numeric_answer: string;
  solution: string;
};
type Saved = {
  id: number;
  name: string;
  data: { questions?: BankQuestion[] };
  created_by_name: string;
  is_owner: boolean;
  created_at: string;
};
type Kind = 'papers' | 'tests';

const inputCls =
  'w-full rounded-xl border border-[#ded9cf] bg-[#f8f9fb] px-3 py-2 text-sm outline-none transition focus:border-[#a3161b] focus:ring-2 focus:ring-[#a3161b]/15';
const cardCls = 'rounded-2xl border border-[#ded9cf] bg-white p-5 shadow-sm';
const btnGold =
  'inline-flex items-center gap-2 rounded-xl bg-[#c28535] px-4 py-2 text-sm font-semibold text-white hover:opacity-90 disabled:opacity-50';
const JSON_HEADERS = { 'Content-Type': 'application/json' };

// The API may return a plain list or a paginated {results: [...]}.
function listOf<T>(r: unknown): T[] {
  if (Array.isArray(r)) return r as T[];
  if (r && typeof r === 'object' && Array.isArray((r as { results?: unknown }).results)) {
    return (r as { results: T[] }).results;
  }
  return [];
}

function errorText(e: unknown, fallback: string) {
  return e instanceof Error ? e.message : fallback;
}

export function SavedDocsTab() {
  const [kind, setKind] = useState<Kind>('papers');
  const [items, setItems] = useState<Saved[]>([]);
  const [bank, setBank] = useState<BankQuestion[]>([]);
  const [picked, setPicked] = useState<number[]>([]);
  const [name, setName] = useState('');
  const [open, setOpen] = useState<Saved | null>(null);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string | null>(null);

  const load = async (k: Kind) => {
    setItems(listOf<Saved>(await apiFetch<unknown>(`/questions/${k}/`)));
  };

  useEffect(() => {
    load(kind).catch((e) => setErr(errorText(e, 'Could not load saved items.')));
    setOpen(null);
  }, [kind]);

  useEffect(() => {
    apiFetch<unknown>('/questions/')
      .then((r) => setBank(listOf<BankQuestion>(r)))
      .catch((e) => setErr(errorText(e, 'Could not load the question bank.')));
  }, []);

  const toggle = (id: number) =>
    setPicked((p) => (p.includes(id) ? p.filter((x) => x !== id) : [...p, id]));

  const save = async () => {
    if (!name.trim() || picked.length === 0) {
      setErr('Give it a name and pick at least one question.');
      return;
    }
    setBusy(true);
    setErr(null);
    try {
      const questions = bank.filter((q) => picked.includes(q.id));
      await apiFetch(`/questions/${kind}/`, {
        method: 'POST',
        headers: JSON_HEADERS,
        body: JSON.stringify({ name: name.trim(), data: { questions, count: questions.length } }),
      });
      setName('');
      setPicked([]);
      await load(kind);
    } catch (e) {
      setErr(errorText(e, 'Could not save.'));
    } finally {
      setBusy(false);
    }
  };

  const remove = async (item: Saved) => {
    if (!window.confirm(`Delete "${item.name}"?`)) return;
    try {
      await apiFetch(`/questions/${kind}/${item.id}/`, { method: 'DELETE' });
      if (open?.id === item.id) setOpen(null);
      await load(kind);
    } catch (e) {
      setErr(errorText(e, 'Only the person who created this can delete it.'));
    }
  };

  return (
    <div className="space-y-5">
      <div className="inline-flex gap-1 rounded-full bg-[#eceef3] p-1">
        {(['papers', 'tests'] as Kind[]).map((k) => (
          <button
            key={k}
            onClick={() => setKind(k)}
            className={`rounded-full px-3.5 py-1.5 text-xs font-semibold capitalize transition ${
              kind === k ? 'bg-white text-[#a3161b] shadow-sm' : 'text-slate-600 hover:text-slate-900'
            }`}
          >
            {k}
          </button>
        ))}
      </div>

      <div className={`${cardCls} space-y-4`}>
        <h3 className="font-semibold text-slate-900">New {kind === 'papers' ? 'paper' : 'test'}</h3>
        <input value={name} onChange={(e) => setName(e.target.value)} placeholder="Name" className={inputCls} />
        <div className="max-h-72 overflow-y-auto rounded-xl border border-[#ded9cf]">
          {bank.length === 0 && <p className="p-4 text-sm text-slate-500">No questions in the bank yet.</p>}
          {bank.map((q) => (
            <label key={q.id} className="flex cursor-pointer items-start gap-3 border-b border-[#f1ede6] p-3 text-sm last:border-0 hover:bg-[#fdfcfb]">
              <input type="checkbox" checked={picked.includes(q.id)} onChange={() => toggle(q.id)} className="mt-1" />
              <span>
                <span className="font-medium text-slate-900">{q.text}</span>
                <span className="block text-xs text-slate-500">
                  {q.subject_name} • {q.chapter} • {q.qtype}
                </span>
              </span>
            </label>
          ))}
        </div>
        <div className="flex items-center gap-3">
          <button onClick={save} disabled={busy} className={btnGold}>
            {busy ? 'Saving...' : `Save ${kind === 'papers' ? 'paper' : 'test'} (${picked.length})`}
          </button>
          {err && <span className="text-sm text-[#a3161b]">{err}</span>}
        </div>
      </div>

      <div className="space-y-3">
        <h3 className="font-semibold text-slate-900">Saved {kind}</h3>
        {items.length === 0 && <p className="text-sm text-slate-500">Nothing saved yet.</p>}
        {items.map((item) => (
          <div key={item.id} className={`${cardCls} flex flex-wrap items-center justify-between gap-3`}>
            <button onClick={() => setOpen(open?.id === item.id ? null : item)} className="text-left">
              <p className="font-semibold text-slate-900">{item.name}</p>
              <p className="text-xs text-slate-500">
                {item.data.questions?.length ?? 0} questions • by {item.created_by_name || 'unknown'} •{' '}
                {new Date(item.created_at).toLocaleDateString()}
              </p>
            </button>
            {item.is_owner && (
              <button onClick={() => remove(item)} className="inline-flex items-center gap-1 text-xs font-semibold text-[#a3161b] hover:underline">
                <Trash2 className="h-3.5 w-3.5" /> Delete
              </button>
            )}
          </div>
        ))}
        {open && (
          <div className={`${cardCls} space-y-3`}>
            <h4 className="font-semibold text-slate-900">{open.name}</h4>
            {(open.data.questions ?? []).map((q, i) => (
              <div key={q.id} className="border-t border-[#f1ede6] pt-2 text-sm">
                <p className="font-medium text-slate-900">
                  {i + 1}. {q.text}
                </p>
                <p className="text-xs text-slate-500">
                  {q.subject_name} • {q.chapter} • {q.qtype}
                </p>
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  );
}
