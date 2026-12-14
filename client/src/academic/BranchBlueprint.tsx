import React, { useEffect, useRef, useState } from 'react';
import { Building2, Check, Pencil, Plus, Trash2 } from 'lucide-react';
import { BUILDING_USES, Building, CAMPUSES, Site, loadSites, saveSites } from './sites';
import { Card } from './ui';
import { NumberInput } from '../components/NumberInput';

const field = 'mt-1 w-full px-3 py-2.5 rounded-xl border border-[#ded9cf] bg-white text-sm text-slate-900 outline-none focus:border-[#c7222a]';

export const BranchPicker: React.FC<{ siteId: string; onPick: (id: string) => void }> = ({ siteId, onPick }) => {
  const [sites, setSites] = useState<Site[]>(loadSites);
  const [renaming, setRenaming] = useState<string | null>(null);
  const [draft, setDraft] = useState('');
  const current = sites.find((s) => s.id === siteId) ?? sites[0];
  const [campus, setCampus] = useState(current?.campus ?? 'dvg');

  const commit = (list: Site[]) => { setSites(list); saveSites(list); };
  const add = () => {
    const n = sites.filter((s) => s.campus === campus).length + 1;
    const site: Site = { id: `${campus}-${Date.now() % 100000}`, campus, name: `Branch ${n}`, buildings: [] };
    commit([...sites, site]); onPick(site.id); setRenaming(site.id); setDraft(site.name);
  };
  const rename = (id: string) => { const name = draft.trim(); if (name) commit(sites.map((s) => (s.id === id ? { ...s, name } : s))); setRenaming(null); };
  const remove = (id: string) => {
    const rest = sites.filter((s) => s.id !== id);
    commit(rest);
    if (id === siteId) onPick((rest.find((s) => s.campus === campus) ?? rest[0]).id);
  };
  const list = sites.filter((s) => s.campus === campus);

  return (
    <Card title="Choose the branch you are setting up">
      <div className="flex flex-wrap gap-2 mb-4">
        {CAMPUSES.map((c) => (
          <button key={c.id} onClick={() => { setCampus(c.id); const first = sites.find((s) => s.campus === c.id); if (first) onPick(first.id); }}
            className={`px-4 py-2 rounded-xl text-xs font-bold border transition ${campus === c.id ? 'bg-[#a3161b] text-white border-[#a3161b]' : 'bg-white text-slate-700 border-[#ded9cf] hover:text-[#a3161b]'}`}>
            {c.code} · {c.name} <span className="opacity-70">({sites.filter((s) => s.campus === c.id).length})</span>
          </button>
        ))}
      </div>
      <div className="grid sm:grid-cols-2 lg:grid-cols-3 gap-3">
        {list.map((s) => {
          const on = s.id === siteId;
          return (
            <div key={s.id} onClick={() => onPick(s.id)} role="button" tabIndex={0} onKeyDown={(e) => e.key === 'Enter' && onPick(s.id)}
              className={`cursor-pointer rounded-2xl border p-3.5 transition ${on ? 'border-[#a3161b] bg-[#fff6f4] shadow-sm' : 'border-[#ece4da] bg-white hover:border-[#c28535]'}`}>
              <div className="flex items-center gap-2">
                <Building2 className={`w-4 h-4 shrink-0 ${on ? 'text-[#a3161b]' : 'text-slate-500'}`} />
                {renaming === s.id ? (
                  <input autoFocus value={draft} onClick={(e) => e.stopPropagation()} onChange={(e) => setDraft(e.target.value)} onKeyDown={(e) => { if (e.key === 'Enter') rename(s.id); }}
                    className="flex-1 min-w-0 text-sm font-bold border-b border-[#c7222a] outline-none bg-transparent" aria-label="Branch name" />
                ) : <b className="flex-1 min-w-0 truncate text-sm text-slate-900">{s.name}</b>}
                {renaming === s.id
                  ? <button onClick={(e) => { e.stopPropagation(); rename(s.id); }} className="p-1.5 text-emerald-700" aria-label="Save name"><Check className="w-4 h-4" /></button>
                  : <button onClick={(e) => { e.stopPropagation(); setRenaming(s.id); setDraft(s.name); }} className="p-1.5 text-slate-500 hover:text-[#a3161b]" aria-label="Rename branch"><Pencil className="w-3.5 h-3.5" /></button>}
                {list.length > 1 && <button onClick={(e) => { e.stopPropagation(); if (window.confirm(`Remove ${s.name} and its building details?`)) remove(s.id); }} className="p-1.5 text-slate-500 hover:text-red-600" aria-label="Remove branch"><Trash2 className="w-3.5 h-3.5" /></button>}
              </div>
              <p className="mt-1.5 text-[11px] text-slate-500">{s.buildings.length} building{s.buildings.length === 1 ? '' : 's'}{on ? ' · selected' : ''}</p>
            </div>
          );
        })}
        <button onClick={add} className="rounded-2xl border-2 border-dashed border-[#d9cdbb] p-3.5 text-xs font-bold text-[#a3161b] hover:bg-[#fff6f4] inline-flex items-center justify-center gap-1.5 min-h-[68px]"><Plus className="w-4 h-4" />Add a branch</button>
      </div>
    </Card>
  );
};

// An edit form that scrolls into view and takes focus when it opens, so it is clear the editing panel has opened.
export const EditSpot: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const ref = useRef<HTMLDivElement>(null);
  useEffect(() => {
    ref.current?.scrollIntoView({ behavior: 'smooth', block: 'start' });
    ref.current?.querySelector<HTMLInputElement>('input')?.focus({ preventScroll: true });
  }, []);
  return <div ref={ref} className="scroll-mt-24 rounded-2xl ring-2 ring-[#a3161b]/40 shadow-lg">{children}</div>;
};

const blank = (): Building => ({ id: '', name: '', use: 'Classrooms', floors: 3, landmark: '', incharge: '', phone: '' });

export const BuildingInfo: React.FC<{ siteId: string }> = ({ siteId }) => {
  const [sites, setSites] = useState<Site[]>(loadSites);
  const [form, setForm] = useState<Building | null>(null);
  const site = sites.find((s) => s.id === siteId);
  if (!site) return null;
  const commit = (buildings: Building[]) => { const next = sites.map((s) => (s.id === siteId ? { ...s, buildings } : s)); setSites(next); saveSites(next); };
  const save = () => {
    if (!form || !form.name.trim()) return;
    const b = { ...form, name: form.name.trim(), id: form.id || `b${Date.now() % 1000000}` };
    commit(form.id ? site.buildings.map((x) => (x.id === b.id ? b : x)) : [...site.buildings, b]);
    setForm(null);
  };
  const totalFloors = site.buildings.reduce((a, b) => a + b.floors, 0);

  return (
    <div className="space-y-5">
      <Card title={`Buildings at ${site.name}`} right={<button onClick={() => setForm(blank())} className="px-4 py-2 rounded-xl bg-[#a3161b] text-white text-xs font-semibold">Add building</button>}>
        {site.buildings.length === 0 ? (
          <p className="py-6 text-sm text-slate-500 text-center">No buildings added for this branch yet. Press Add building and enter its name, use and floors.</p>
        ) : (
          <>
            <p className="text-xs text-slate-500 mb-3">{site.buildings.length} buildings · {totalFloors} floors in total</p>
            <ul className="divide-y divide-[#f3ede6]">
              {site.buildings.map((b) => (
                <li key={b.id} className="py-3 flex flex-wrap items-center gap-3">
                  <span className="w-10 h-10 rounded-xl bg-[#fff1ef] text-[#a3161b] inline-flex items-center justify-center shrink-0"><Building2 className="w-5 h-5" /></span>
                  <span className="min-w-0 flex-1">
                    <b className="block text-sm text-slate-900">{b.name}</b>
                    <span className="text-[11px] text-slate-500">{b.use} · {b.floors} floor{b.floors === 1 ? '' : 's'}{b.landmark ? ` · ${b.landmark}` : ''}{b.incharge ? ` · In charge ${b.incharge}${b.phone ? ` (${b.phone})` : ''}` : ''}</span>
                  </span>
                  <button onClick={() => setForm({ ...b })} className="px-3 py-1.5 rounded-xl border border-[#ded9cf] text-xs font-semibold text-slate-700 hover:text-[#a3161b]">Edit</button>
                  <button onClick={() => commit(site.buildings.filter((x) => x.id !== b.id))} className="p-2 text-slate-500 hover:text-red-600" aria-label={`Remove ${b.name}`}><Trash2 className="w-4 h-4" /></button>
                </li>
              ))}
            </ul>
          </>
        )}
      </Card>
      {form && (
        <EditSpot key={form.id || 'new'}><Card title={form.id ? `Editing ${form.name || 'building'}` : 'New building'}>
          <div className="grid sm:grid-cols-2 lg:grid-cols-3 gap-4">
            <label className="text-xs text-slate-500 lg:col-span-2">Building name<input value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} placeholder="e.g. Science block" className={field} /></label>
            <label className="text-xs text-slate-500">Used for<select value={form.use} onChange={(e) => setForm({ ...form, use: e.target.value })} className={field}>{BUILDING_USES.map((u) => <option key={u}>{u}</option>)}</select></label>
            <label className="text-xs text-slate-500">Number of floors<NumberInput type="number" min={1} max={12} value={form.floors} onChange={(e) => setForm({ ...form, floors: Math.max(1, Math.min(12, +e.target.value || 1)) })} className={field} /></label>
            <label className="text-xs text-slate-500 lg:col-span-2">Location or landmark<input value={form.landmark} onChange={(e) => setForm({ ...form, landmark: e.target.value })} placeholder="e.g. Behind the playground" className={field} /></label>
            <label className="text-xs text-slate-500">Person in charge<input value={form.incharge} onChange={(e) => setForm({ ...form, incharge: e.target.value })} className={field} /></label>
            <label className="text-xs text-slate-500">Mobile<input inputMode="tel" value={form.phone} onChange={(e) => setForm({ ...form, phone: e.target.value.replace(/\D/g, '').slice(0, 10) })} className={field} /></label>
          </div>
          <div className="mt-4 flex gap-3">
            <button disabled={!form.name.trim()} onClick={save} className="px-5 py-2.5 rounded-xl bg-[#a3161b] text-white text-xs font-semibold disabled:opacity-40">Save building</button>
            <button onClick={() => setForm(null)} className="px-5 py-2.5 rounded-xl border border-[#ded9cf] text-xs font-semibold text-slate-600">Cancel</button>
          </div>
        </Card></EditSpot>
      )}
    </div>
  );
};
