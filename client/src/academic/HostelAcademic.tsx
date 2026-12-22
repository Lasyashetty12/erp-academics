import { usePS } from './persist';
import { Blueprint3D, Floor3D } from './Blueprint3D';
import React, { useMemo, useState } from 'react';
import { Shuffle } from 'lucide-react';
import { HostelPlan, PlanFloor } from './HostelPlan';
import { lazyWithRetry } from '../utils/lazyWithRetry';
const HostelDashboard = lazyWithRetry(() => import('../pages/HostelDashboard').then((m) => ({ default: m.HostelDashboard })));
import {
  BLOCKS, BlockDef, RoomDef, Student, bedName, blockCapacity, blockRooms, hostelOccupants, sectionById, studentAvg,
} from './sampleData';
import { Avatar, Bar, Card, Chip, GREEN, AMBER, RED, PageHead, StatCard, TabBar } from './uiPeople';
import { OutpassFlow } from './OutpassFlow';
import { saveHostelPlacements } from './workspace';
import { HostelRequests } from './HostelRequests';

const TABS = ['Blueprint', 'Requests', 'Room Shuffle', 'Outpass', 'Records'];

export const HostelAcademic: React.FC<{ onExit: () => void; initialTab?: string }> = ({ onExit, initialTab = 'Blueprint' }) => {
  const [tab, setTab] = usePS('hostel-' + initialTab, 'tab', initialTab);
  // Requests belongs to the main Hostel page, not to the separate Outpass entry that reuses this screen.
  const tabs = initialTab === 'Blueprint' ? TABS : TABS.filter((t) => t !== 'Requests');
  const [ver, setVer] = useState(0); // bump after a shuffle is applied
  return (
    <div className="space-y-5 max-w-7xl mx-auto">
      <PageHead title="Hostel" sub="Demo College · blocks, rooms, shuffle and outpass" onBack={onExit} />
      <TabBar items={tabs} value={tab} onChange={setTab} />
      {tab === 'Blueprint' && <Blueprint key={ver} />}
      {tab === 'Requests' && <HostelRequests />}
      {tab === 'Room Shuffle' && <ShuffleView onApplied={() => setVer((v) => v + 1)} />}
      {tab === 'Outpass' && <OutpassFlow />}
      {tab === 'Records' && <React.Suspense fallback={<p className="py-10 text-center text-sm text-slate-500">Loading…</p>}><HostelDashboard /></React.Suspense>}
    </div>
  );
};

// ---------- blueprint ----------
const shortName = (label: string) => label.replace(/^Room\s*/i, '');
const NoBlocks: React.FC = () => <div className="rounded-2xl bg-white p-6 text-sm text-slate-600">No hostel blocks yet. Open <b>Blueprint</b> in the sidebar and add a hostel first.</div>;
export const Blueprint: React.FC = () => (BLOCKS.length ? <BlueprintView /> : <NoBlocks />);
const BlueprintView: React.FC = () => {
  const [bid, setBid] = useState(BLOCKS[0].id);
  const [sel, setSel] = useState<string | null>(null);
  const block = BLOCKS.find((b) => b.id === bid)!;
  const rooms = useMemo(() => blockRooms(block), [block]);
  const occ = useMemo(() => { const m = new Map<string, Student[]>(); hostelOccupants(block.name).forEach((s) => { const a = m.get(s.hostel!.room) || []; a.push(s); m.set(s.hostel!.room, a); }); return m; }, [block]);
  const cap = blockCapacity(block); const used = Array.from(occ.values()).reduce((a, v) => a + v.length, 0);
  const floors3d: Floor3D[] = useMemo(() => block.floors.map((f, fi) => ({ name: f.name, boxes: rooms.filter((r) => r.floorIdx === fi).map((r) => { const n = (occ.get(r.label) || []).length; return { id: r.label, label: shortName(r.label), sub: `${n}/${r.share}`, fill: n / r.share }; }) })), [block, rooms, occ]);
  const planFloors: PlanFloor[] = useMemo(() => block.floors.map((f, fi) => ({ name: f.name, rooms: rooms.filter((r) => r.floorIdx === fi).map((r) => ({ id: r.label, label: r.label, beds: r.share, used: (occ.get(r.label) || []).length })) })), [block, rooms, occ]);
  const selRoom = rooms.find((r) => r.label === sel) || null; const people = sel ? occ.get(sel) || [] : [];
  return (
    <div className="space-y-5">
      <div className="flex flex-wrap gap-2">{BLOCKS.map((b) => <Chip key={b.id} active={bid === b.id} onClick={() => { setBid(b.id); setSel(null); }}>{b.name.split(' - ').slice(0, 2).join(' · ')} ({b.gender === 'Male' ? 'Boys' : 'Girls'})</Chip>)}</div>
      <div className="grid grid-cols-2 lg:grid-cols-6 gap-3">
        <StatCard label="Floors" value={block.floors.length} tone="slate" />
        <StatCard label="Rooms" value={rooms.length} tone="slate" />
        <StatCard label="Bed capacity" value={cap} />
        <StatCard label="Occupied" value={used} tone="green" />
        <StatCard label="Vacant" value={cap - used} tone="gold" />
        <div className="rounded-2xl border border-[#ece4da] bg-white p-4"><p className="text-[11px] text-slate-500">Warden</p><p className="mt-1 text-sm font-semibold text-slate-900">{block.warden.name}</p><p className="text-[11px] text-slate-500">{block.warden.phone}</p></div>
      </div>
      <div className="grid lg:grid-cols-[1fr_300px] gap-5 items-start">
        <Card title={`${block.name} · ${block.gender === 'Male' ? 'Boys' : 'Girls'} hostel`} right={<span className="text-[11px] text-slate-500">Rooms around a courtyard</span>}>
          <HostelPlan floors={planFloors} selected={sel} onSelect={setSel} />
          <div className="mt-5 pt-4 border-t border-[#f0ebe4]"><p className="text-xs font-semibold text-slate-700 mb-2">3D model · tap a room</p><Blueprint3D floors={floors3d} selected={sel} onSelect={setSel} height={400} /></div>
        </Card>
        <Card title={selRoom ? `${selRoom.label} · ${selRoom.floor}` : 'Room details'}>
          {!selRoom ? <p className="text-sm text-slate-500">Select a room on the plan to see who sleeps there.</p> : (
            <div className="space-y-3">
              <p className="text-xs text-slate-500">{selRoom.share} sharing · {people.length} occupied · {selRoom.share - people.length} vacant</p>
              {Array.from({ length: selRoom.share }).map((_, i) => { const p = people[i]; return (
                <div key={i} className="flex items-center gap-3 p-2 rounded-xl border border-[#ece4da]">
                  {p ? <Avatar name={p.name} pid={p.id} size={38} /> : <span className="w-[38px] h-[38px] rounded-full border-2 border-dashed border-slate-300" />}
                  <span className="min-w-0 flex-1 text-xs"><b className="block text-slate-900 truncate">{p ? p.name : 'Vacant'}</b><span className="text-slate-500">{bedName(selRoom.share, i)}{p ? ` · ${sectionById(p.sectionId)!.title}` : ''}</span></span>
                  {p && <b className="text-xs text-slate-700">{studentAvg(p.id)}%</b>}
                </div>); })}
            </div>
          )}
        </Card>
      </div>
    </div>
  );
};

// ---------- shuffle by test performance ----------
type Mode = 'mix' | 'level';
const seeded = (seed: number) => { let a = seed || 1; return () => { a = (a * 1664525 + 1013904223) % 4294967296; return a / 4294967296; }; };

const ShuffleView: React.FC<{ onApplied: () => void }> = ({ onApplied }) => (BLOCKS.length ? <ShuffleInner onApplied={onApplied} /> : <NoBlocks />);
const ShuffleInner: React.FC<{ onApplied: () => void }> = ({ onApplied }) => {
  const [bid, setBid] = useState(BLOCKS[0].id); const [mode, setMode] = useState<Mode>('mix'); const [seed, setSeed] = useState(1); const [done, setDone] = useState(false);
  const block = BLOCKS.find((b) => b.id === bid)!;
  const students = useMemo(() => hostelOccupants(block.name), [block, done]); // eslint-disable-line react-hooks/exhaustive-deps
  const plan = useMemo(() => {
    const rooms = blockRooms(block); const rnd = seeded(seed * 7919);
    const ranked = [...students].map((s) => ({ s, score: studentAvg(s.id) + (mode === 'mix' ? rnd() * 6 : 0) })).sort((a, b) => b.score - a.score);
    const order = [...rooms]; if (mode === 'mix') order.sort(() => rnd() - 0.5);
    const slots: Student[][] = order.map(() => []);
    if (mode === 'level') { let ri = 0; ranked.forEach(({ s }) => { while (ri < order.length && slots[ri].length >= order[ri].share) ri++; if (ri < order.length) slots[ri].push(s); }); }
    else { let pass = 0, placed = 0; while (placed < ranked.length && pass < 10) { const idx = [...order.keys()]; if (pass % 2) idx.reverse(); for (const i of idx) { if (placed >= ranked.length) break; if (slots[i].length < order[i].share) { slots[i].push(ranked[placed++].s); } } pass++; } }
    return order.map((r, i) => ({ room: r, people: slots[i] })).filter((x) => x.people.length).sort((a, b) => a.room.no - b.room.no);
  }, [students, mode, seed, block]);
  const moves = plan.flatMap((p) => p.people.map((s, i) => ({ s, to: p.room, bed: bedName(p.room.share, i) }))).filter((m) => m.s.hostel!.room !== m.to.label);
  const slowN = students.filter((s) => studentAvg(s.id) < 45).length; const strongN = students.filter((s) => studentAvg(s.id) >= 65).length;
  const mixedRooms = plan.filter((p) => p.people.some((s) => studentAvg(s.id) < 45) && p.people.some((s) => studentAvg(s.id) >= 65)).length;
  const roomAvg = (p: Student[]) => Math.round(p.reduce((a, s) => a + studentAvg(s.id), 0) / Math.max(1, p.length));
  const apply = () => { plan.forEach((p) => p.people.forEach((s, i) => { s.hostel = { block: block.name, floor: p.room.floor, room: p.room.label, bed: bedName(p.room.share, i), campusId: block.id, roomId: p.room.id, position: i }; })); saveHostelPlacements(plan.flatMap((p) => p.people)); setDone(true); onApplied(); };
  return (
    <div className="space-y-5">
      <Card>
        <div className="flex flex-wrap items-center gap-3 justify-between">
          <div className="flex flex-wrap gap-2">{BLOCKS.map((b) => <Chip key={b.id} active={bid === b.id} onClick={() => { setBid(b.id); setDone(false); }}>{b.name.split(' - ').slice(0, 2).join(' · ')}</Chip>)}</div>
          <div className="flex flex-wrap gap-2 items-center">
            <Chip active={mode === 'mix'} onClick={() => { setMode('mix'); setDone(false); }}>Mix slow and strong learners</Chip><Chip active={mode === 'level'} onClick={() => { setMode('level'); setDone(false); }}>Same level together</Chip>
            <button onClick={() => { setMode('mix'); setSeed((x) => x + 1); setDone(false); }} className="inline-flex items-center gap-1.5 px-4 py-2 rounded-xl bg-[#c28535] text-white text-xs font-semibold hover:bg-[#a9702a]"><Shuffle className="w-3.5 h-3.5" />Shuffle based on performance</button>
            <button onClick={apply} disabled={done || moves.length === 0} className="px-4 py-2 rounded-xl bg-[#a3161b] text-white text-xs font-semibold disabled:opacity-40">{done ? 'Applied' : `Apply (${moves.length} moves)`}</button>
          </div>
        </div>
        <p className="text-xs text-slate-500 mt-3">{mode === 'mix' ? 'Uses each student\'s average test score so slow learners share a room with higher performers and can learn from them.' : 'Students with similar average test scores share a room.'} Based on every test result this term.</p>
      </Card>
      <div className="grid grid-cols-2 lg:grid-cols-4 gap-3">
        <StatCard label="Students in block" value={students.length} tone="slate" />
        <StatCard label="Slow learners (below 45%)" value={slowN} />
        <StatCard label="Strong performers (65%+)" value={strongN} tone="green" />
        <StatCard label="Rooms mixing both" value={mixedRooms} suffix={`of ${plan.length} rooms`} tone="gold" />
      </div>
      <div className="grid xl:grid-cols-[1fr_380px] gap-5 items-start">
        <Card title="Proposed rooms" right={<span className="text-[11px] text-slate-500">average test % per room</span>}>
          <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-4 gap-2.5">
            {plan.map((p) => { const a = roomAvg(p.people); return (
              <div key={p.room.label} className="rounded-xl border border-[#ece4da] p-2.5">
                <div className="flex justify-between text-xs"><b className="text-slate-900">{p.room.label}</b><span className="text-slate-500">{p.room.floor.replace(' Floor', '')}</span></div>
                <div className="mt-1.5 mb-2"><Bar value={a} color={a >= 60 ? GREEN : a >= 45 ? AMBER : RED} h="h-1.5" /></div>
                {p.people.map((s) => <p key={s.id} className="flex justify-between items-center text-[11px] text-slate-600 leading-5"><span className="truncate inline-flex items-center gap-1.5"><i className="w-1.5 h-1.5 rounded-full shrink-0" style={{ background: studentAvg(s.id) >= 65 ? GREEN : studentAvg(s.id) < 45 ? RED : AMBER }} />{s.name}</span><b className="text-slate-800 ml-2">{studentAvg(s.id)}%</b></p>)}
              </div>); })}
          </div>
        </Card>
        <Card title={`Changes (${moves.length})`}>
          {moves.length === 0 ? <p className="text-sm text-slate-500">Rooms already match this plan.</p> : (
            <ul className="divide-y divide-[#f3ede6]">
              {moves.map((m) => <li key={m.s.id} className="py-2 flex items-center gap-2.5 text-xs"><Avatar name={m.s.name} pid={m.s.id} size={30} /><span className="min-w-0 flex-1"><b className="block text-slate-900 truncate">{m.s.name} <span className="text-slate-500 font-normal">· {studentAvg(m.s.id)}%</span></b><span className="text-slate-500">{m.s.hostel!.room} → <b className="text-[#a3161b]">{m.to.label}</b> · {m.bed}</span></span></li>)}
            </ul>
          )}
        </Card>
      </div>
    </div>
  );
};
