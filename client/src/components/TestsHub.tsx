import React, { useState } from 'react';
import { TestsPage } from '../pages/TestsPage';
import { PaperStudioFrame } from './PaperStudioFrame';

/** The Tests menu: the existing online/offline test list, plus the question-paper test builder (Paper Studio) as a second tab. */
export function TestsHub() {
  const [tab, setTab] = useState<'list' | 'builder'>('list');
  return (
    <div className="space-y-5">
      <div className="flex items-center gap-1.5 bg-slate-100 p-1.5 rounded-2xl text-xs font-bold w-fit">
        {([['list', 'Online & Offline Tests'], ['builder', 'Question Paper Tests']] as const).map(([v, l]) => (
          <button key={v} onClick={() => setTab(v)} className={`px-3.5 py-1.5 rounded-xl transition ${tab === v ? 'bg-white shadow-xs text-indigo-700' : 'text-slate-500'}`}>
            {l}
          </button>
        ))}
      </div>
      {tab === 'list' ? <TestsPage /> : <PaperStudioFrame mode="tests" offset={250} />}
    </div>
  );
}
