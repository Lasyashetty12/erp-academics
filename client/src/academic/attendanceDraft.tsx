import React, { useCallback, useEffect, useState } from 'react';
import { DayCode } from './attendanceApi';

type Draft = Record<number, DayCode>;
const read = (key: string): Draft => {
  try { return JSON.parse(localStorage.getItem(key) || '{}') as Draft; } catch { return {}; }
};

/** Marks made on screen but not yet saved. They are kept on this device, so a refresh does not lose them. */
export function useAttendanceDraft(key: string) {
  const [draft, setDraft] = useState<Draft>(() => read(key));
  useEffect(() => { setDraft(read(key)); }, [key]);
  const write = useCallback((d: Draft) => {
    setDraft(d);
    try {
      if (Object.keys(d).length) localStorage.setItem(key, JSON.stringify(d)); else localStorage.removeItem(key);
    } catch { /* storage full or blocked: the draft still works until the page is closed */ }
  }, [key]);
  return {
    draft,
    set: (id: number, code: DayCode) => write({ ...draft, [id]: code }),
    setMany: (ids: number[], code: DayCode) => write({ ...draft, ...Object.fromEntries(ids.map((i) => [i, code])) }),
    clear: () => write({}),
    count: Object.keys(draft).length,
  };
}

/** Draft status line with Save and Discard. Shown only while there is something unsaved. */
export const DraftBar: React.FC<{ count: number; busy: boolean; message: string | null; onSave: () => void; onDiscard: () => void }> = ({ count, busy, message, onSave, onDiscard }) => (
  <div className={`flex flex-wrap items-center gap-3 rounded-2xl border px-4 py-3 text-sm ${count ? 'border-amber-300 bg-amber-50' : 'border-[#ece6dc] bg-white'}`}>
    <span className="flex-1 min-w-[180px]">
      {count ? <><b className="text-amber-800">Draft · {count} mark{count === 1 ? '' : 's'} not saved yet</b><span className="block text-[11px] text-slate-500">Kept on this device. Nothing reaches the college record until you save.</span></>
        : <span className="text-slate-500">{message || 'No unsaved changes.'}</span>}
    </span>
    {count > 0 && (
      <>
        <button disabled={busy} onClick={onDiscard} className="px-3 py-1.5 rounded-xl border border-[#ded9cf] bg-white text-xs font-semibold text-slate-700 disabled:opacity-40">Discard draft</button>
        <button disabled={busy} onClick={onSave} className="px-4 py-1.5 rounded-xl bg-[#a3161b] text-white text-xs font-semibold disabled:opacity-40">{busy ? 'Saving…' : 'Save attendance'}</button>
      </>
    )}
  </div>
);

export const PALBtn: React.FC<{ current: DayCode | null; drafted: boolean; onPick: (c: 'P' | 'A' | 'L') => void }> = ({ current, drafted, onPick }) => (
  <span className="inline-flex gap-1">
    {(['P', 'A', 'L'] as const).map((k) => (
      <button key={k} onClick={() => onPick(k)}
        className={`w-8 h-8 rounded-lg text-xs font-bold transition ${current === k ? (k === 'P' ? 'bg-emerald-500 text-white' : k === 'A' ? 'bg-red-500 text-white' : 'bg-amber-400 text-white') + (drafted ? ' ring-2 ring-offset-1 ring-amber-400' : '') : 'bg-slate-100 text-slate-500 hover:bg-slate-200'}`}>{k}</button>
    ))}
  </span>
);
