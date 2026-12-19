import { useState } from 'react';
import { Check, Copy, Link2, Share2 } from 'lucide-react';

// A student opens this link on any device, signs in, and lands straight on the test.
export const testLink = (id: number | string) => `${window.location.origin}/?attend=${id}`;

export function TestLink({ id, title }: { id: number | string; title?: string }) {
  const [done, setDone] = useState(false);
  const url = testLink(id);
  const copy = async () => {
    try { await navigator.clipboard.writeText(url); } catch {
      const t = document.createElement('textarea'); t.value = url; document.body.appendChild(t); t.select(); document.execCommand('copy'); t.remove();
    }
    setDone(true); setTimeout(() => setDone(false), 2000);
  };
  const share = () => { (navigator as Navigator & { share?: (d: object) => Promise<void> }).share?.({ title: title || 'Online test', text: `Attend the test${title ? `: ${title}` : ''}`, url }).catch(() => undefined); };
  return (
    <div className="flex flex-wrap items-center gap-2 rounded-xl border border-[#e7d9c0] bg-[#fffaf0] px-3 py-2 text-sm">
      <Link2 className="h-4 w-4 text-[#8a5a1f] shrink-0" />
      <input readOnly value={url} onFocus={(e) => e.currentTarget.select()} aria-label="Test link" className="min-w-0 flex-1 bg-transparent text-xs text-slate-700 outline-none" />
      <button type="button" onClick={copy} className="inline-flex items-center gap-1 rounded-lg border border-[#ded9cf] bg-white px-2.5 py-1 text-xs font-semibold text-slate-700 hover:text-[#a3161b]">
        {done ? <><Check className="h-3.5 w-3.5" /> Copied</> : <><Copy className="h-3.5 w-3.5" /> Copy link</>}
      </button>
      {typeof navigator !== 'undefined' && 'share' in navigator && (
        <button type="button" onClick={share} className="inline-flex items-center gap-1 rounded-lg border border-[#ded9cf] bg-white px-2.5 py-1 text-xs font-semibold text-slate-700 hover:text-[#a3161b]"><Share2 className="h-3.5 w-3.5" /> Share</button>
      )}
    </div>
  );
}
