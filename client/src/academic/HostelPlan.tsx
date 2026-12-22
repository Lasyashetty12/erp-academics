import React, { useEffect, useRef } from 'react';
import { Plus } from 'lucide-react';

// The hostel floor plan, shared by Blueprint > Hostels and Hostel > Blueprint.
export interface PlanRoom { id: string; label: string; beds: number; used: number }
export interface PlanFloor { name: string; rooms: PlanRoom[] }

const tone = (r: PlanRoom) => (!r.used ? { b: '#d8d2c8', bg: '#faf8f5' } : r.used >= r.beds ? { b: '#8c1118', bg: '#fbe9e7' } : { b: '#c28535', bg: '#fdf4e4' });

const RoomBox: React.FC<{ room: PlanRoom; active: boolean; onClick: () => void }> = ({ room: r, active, onClick }) => {
  const t = tone(r);
  return (
    <button type="button" onClick={onClick} aria-pressed={active} title={r.beds ? `${r.label}: ${r.used} of ${r.beds} beds in use` : `${r.label}: beds not set`}
      style={{ borderColor: active ? '#1f1212' : t.b, background: t.bg, boxShadow: active ? '0 0 0 2px #a3161b' : undefined }}
      className={`w-[80px] h-[66px] border-2 rounded-lg px-1 py-1.5 flex flex-col items-center justify-between transition hover:-translate-y-0.5 ${r.beds ? '' : 'border-dashed'}`}>
      <span className="text-[11px] font-bold text-[#4a0709] leading-none max-w-full truncate">{r.label.replace(/^Room\s*/i, '')}</span>
      {r.beds ? (
        <>
          <span className="flex gap-0.5 flex-wrap justify-center">{Array.from({ length: r.beds }, (_, i) => <i key={i} className="w-2.5 h-2.5 rounded-[2px]" style={{ background: i < r.used ? '#8c1118' : 'transparent', border: '1.5px solid #8c1118' }} />)}</span>
          <span className="text-[10px] text-slate-500 leading-none">{r.used}/{r.beds}</span>
        </>
      ) : <span className="text-[10px] font-semibold text-[#93611a] leading-tight mb-1">Set beds</span>}
    </button>
  );
};

/** Rooms either side of a courtyard, a corridor, then the remaining rooms. */
const FloorPlan: React.FC<{ floor: PlanFloor; selected: string | null; onSelect: (id: string) => void; onAdd?: () => void }> = ({ floor: { name, rooms }, selected, onSelect, onAdd }) => {
  const draw = (r: PlanRoom) => <RoomBox key={r.id} room={r} active={selected === r.id} onClick={() => onSelect(r.id)} />;
  const add = onAdd && (
    <button type="button" onClick={onAdd} aria-label={`Add rooms on ${name}`} className="w-[80px] h-[66px] rounded-lg border-2 border-dashed border-[#a3161b]/60 text-[#a3161b] text-[11px] font-semibold flex flex-col items-center justify-center gap-1 hover:bg-[#fff6f4]">
      <Plus className="w-4 h-4" />Add rooms
    </button>
  );
  const side = Math.ceil(rooms.length / 4);
  const same = rooms.length > 0 && rooms[0].beds > 0 && rooms.every((r) => r.beds === rooms[0].beds);
  return (
    <div className="flex flex-col sm:flex-row gap-2 sm:gap-3">
      <div className="sm:w-20 shrink-0 text-[11px] font-bold text-[#8c1118] flex flex-wrap gap-x-2 sm:flex-col sm:justify-center">
        <span>{name}</span><span>{rooms.length} {rooms.length === 1 ? 'room' : 'rooms'} · {same ? `${rooms[0].beds} share` : `${rooms.reduce((a, r) => a + r.beds, 0)} beds`}</span>
      </div>
      <div className="flex-1 min-w-0 overflow-x-auto rounded-xl border-2 border-[#8c1118]/70 bg-[#fffdf9]">
        {rooms.length === 0 ? <div className="flex flex-wrap items-center gap-3 p-2.5 text-xs text-slate-500">{add}No rooms on this floor.</div> : (
          <div className="min-w-[500px] space-y-2 p-2.5">
            <div className="flex gap-2">
              <div className="flex flex-wrap gap-2 flex-1 content-start">{rooms.slice(0, side).map(draw)}</div>
              <div className="w-24 min-h-[66px] rounded-lg border border-dashed border-[#c9d8b8] bg-[#f3f8ec] text-[10px] text-[#55703c] flex items-center justify-center shrink-0">courtyard</div>
              <div className="flex flex-wrap gap-2 flex-1 content-start justify-end">{rooms.slice(side, side * 2).map(draw)}</div>
            </div>
            <div className="h-5 rounded-sm bg-[repeating-linear-gradient(90deg,#efe6d6_0_10px,#f7f0e3_10px_20px)] border border-dashed border-[#d9c9a8] text-[10px] text-[#75653f] flex items-center justify-center">corridor</div>
            {(add || rooms.length > side * 2) && <div className="flex flex-wrap gap-2">{rooms.slice(side * 2).map(draw)}{add}</div>}
          </div>
        )}
      </div>
    </div>
  );
};

/** Every floor, the top one first. `floors` starts at the ground floor. */
export const HostelPlan: React.FC<{ floors: PlanFloor[]; selected: string | null; onSelect: (id: string) => void; onAdd?: (floor: number) => void }> = ({ floors, selected, onSelect, onAdd }) => (
  <>
    <div className="space-y-4">{floors.map((f, i) => <FloorPlan key={f.name} floor={f} selected={selected} onSelect={onSelect} onAdd={onAdd && (() => onAdd(i))} />).reverse()}</div>
    <div className="flex flex-wrap gap-4 mt-4 text-[11px] text-slate-600">
      {[['Full', '#8c1118'], ['Partly filled', '#c28535'], ['Empty', '#d8d2c8']].map(([l, c]) => <span key={l} className="inline-flex items-center gap-1.5"><i className="w-3 h-3 rounded-sm border-2" style={{ borderColor: c }} />{l}</span>)}
      <span className="inline-flex items-center gap-1.5"><i className="w-2.5 h-2.5 rounded-[2px] bg-[#8c1118]" />Bed in use</span>
    </div>
  </>
);

/** The plan with the selected room beside it; on a phone the room is below, so it is scrolled into view. */
export const PlanLayout: React.FC<{ selected: string | null; plan: React.ReactNode; panel: React.ReactNode }> = ({ selected, plan, panel }) => {
  const ref = useRef<HTMLDivElement>(null);
  const shown = useRef(selected);
  useEffect(() => {
    if (shown.current === selected) return;
    shown.current = selected;
    if (selected && window.innerWidth < 1024) ref.current?.scrollIntoView({ block: 'start', behavior: 'smooth' });
  }, [selected]);
  return (
    <div className="grid grid-cols-[minmax(0,1fr)] lg:grid-cols-[minmax(0,1fr)_300px] gap-5 items-start">
      {plan}
      <div ref={ref} className="scroll-mt-24 lg:sticky lg:top-24">{panel}</div>
    </div>
  );
};
