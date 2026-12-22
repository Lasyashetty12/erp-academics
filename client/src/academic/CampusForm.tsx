import React, { useState } from 'react';
import { Check, Minus, Plus, Trash2 } from 'lucide-react';
import { Campus, CampusInput, CampusKind, CampusRoom, HostelType, campusSize, roomLabel, roomSize, saveCampus } from './campuses';
import { floorName } from './classrooms';
import { Card, PageHead } from './uiPeople';

export const box = 'rounded-xl border border-[#ded9cf] bg-white text-sm text-slate-900 outline-none focus:border-[#c7222a]';
const field = `mt-1 w-full px-3 py-2.5 ${box}`;
const primary = 'px-5 py-2.5 rounded-xl bg-[#a3161b] text-white text-xs font-semibold disabled:opacity-40';
const secondary = 'px-5 py-2.5 rounded-xl border border-[#ded9cf] bg-white text-xs font-semibold text-slate-600';
const MAX_FLOORS = 12, MAX_ROOMS = 100;

/** A number box that can be cleared while typing; it only reports whole numbers inside the limits. */
export const NumberBox: React.FC<{ value: number; min: number; max: number; onChange: (n: number) => void; label: string; className?: string }> = ({ value, min, max, onChange, label, className = field }) => {
  const [text, setText] = useState<string | null>(null);
  const type = (t: string) => {
    setText(t);
    const n = Number(t);
    if (t !== '' && Number.isInteger(n) && n >= min && n <= max) onChange(n);
  };
  return <input type="number" inputMode="numeric" aria-label={label} title={`${min} to ${max}`} min={min} max={max} value={text ?? value} onChange={(e) => type(e.target.value)} onBlur={() => setText(null)} className={className} />;
};

type Capacity = Pick<CampusRoom, 'benches' | 'per_bench' | 'beds'>;
type DraftRoom = CampusRoom & { key: number };
const BLANK_CAPACITY: Capacity = { benches: 15, per_bench: 3, beds: 3 };
let nextKey = 1;

/** Benches and students per bench for a college room, or beds for a hostel room. */
const CapacityFields: React.FC<{ kind: CampusKind; value: Capacity; onChange: (v: Capacity) => void; of: string }> = ({ kind, value, onChange, of }) => {
  const small = `w-16 px-2 py-1.5 text-center ${box}`;
  if (kind === 'HOSTEL') return <label className="inline-flex items-center gap-1.5 text-xs text-slate-500"><NumberBox label={`Beds in ${of}`} value={value.beds || 1} min={1} max={8} onChange={(beds) => onChange({ beds })} className={small} />beds</label>;
  return (
    <span className="inline-flex flex-wrap items-center gap-x-3 gap-y-1.5 text-xs text-slate-500">
      <label className="inline-flex items-center gap-1.5"><NumberBox label={`Benches in ${of}`} value={value.benches || 1} min={1} max={80} onChange={(benches) => onChange({ benches, per_bench: value.per_bench })} className={small} />benches</label>
      <select aria-label={`Students per bench in ${of}`} value={value.per_bench} onChange={(e) => onChange({ benches: value.benches, per_bench: +e.target.value })} className={`px-2 py-1.5 ${box}`}>
        {[1, 2, 3].map((n) => <option key={n} value={n}>{n} per bench</option>)}
      </select>
    </span>
  );
};

const BulkCapacity: React.FC<{ kind: CampusKind; start: Capacity; of: string; button: string; onApply: (v: Capacity) => void }> = ({ kind, start, of, button, onApply }) => {
  const [value, setValue] = useState<Capacity>(start);
  return (
    <div className="flex flex-wrap items-center gap-3">
      <CapacityFields kind={kind} value={value} onChange={setValue} of={of} />
      <button type="button" onClick={() => onApply(value)} className="px-3 py-2 rounded-xl border border-[#a3161b] text-[#a3161b] text-xs font-semibold hover:bg-[#fff6f4]">{button}</button>
    </div>
  );
};

const capacityOf = (r: CampusRoom): Capacity => ({ benches: r.benches, per_bench: r.per_bench, beds: r.beds });
// "Room 101" is saved as "101".
const cleanName = (name: string) => name.trim().replace(/^Room\s+(?=\d)/i, '');
const onFloor = (list: DraftRoom[], f: number) => list.filter((r) => r.floor === f);
const newRoom = (list: DraftRoom[], floor: number): DraftRoom => {
  const taken = new Set(list.map((r) => cleanName(r.name).toLowerCase()));
  let n = (floor + 1) * 100 + 1;
  while (taken.has(String(n))) n++;
  const neighbour = onFloor(list, floor).pop();
  return { key: nextKey++, floor, name: `Room ${n}`, ...(neighbour ? capacityOf(neighbour) : BLANK_CAPACITY) };
};
/** Add rooms to the end of a floor, or take them off the end, until it has `count`. */
const resizeFloor = (list: DraftRoom[], f: number, count: number) => {
  const next = [...list];
  while (onFloor(next, f).length < count) next.push(newRoom(next, f));
  const drop = new Set(onFloor(next, f).slice(count).map((r) => r.key));
  return next.filter((r) => !drop.has(r.key));
};

export const CampusForm: React.FC<{ branchId: string; kinds: CampusKind[]; startKind: CampusKind; campus?: Campus; onCancel: () => void; onSaved: (c: Campus) => void }> = ({ branchId, kinds, startKind, campus, onCancel, onSaved }) => {
  const [step, setStep] = useState(0);
  const [info, setInfo] = useState<Omit<CampusInput, 'floors' | 'rooms'>>(() => ({
    kind: campus?.kind ?? (kinds.includes(startKind) ? startKind : kinds[0]), hostel_type: campus?.hostel_type ?? 'BOYS',
    name: campus?.name ?? '', landmark: campus?.landmark ?? '', in_charge: campus?.in_charge ?? '', phone: campus?.phone ?? '',
  }));
  const [floors, setFloors] = useState(campus?.floors ?? 1);
  const [rooms, setRooms] = useState<DraftRoom[]>(() => (campus ? campus.rooms.map((r) => ({ ...r, name: roomLabel(r.name), key: nextKey++ })) : [newRoom([], 0)]));
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);

  const hostel = info.kind === 'HOSTEL';
  const changeFloors = (n: number) => {
    // A new floor starts with as many rooms as the floor below it.
    let next = rooms.filter((r) => r.floor < n);
    for (let f = floors; f < n; f++) next = resizeFloor(next, f, Math.max(1, onFloor(next, f - 1).length));
    setRooms(next);
    setFloors(n);
  };
  const patch = (key: number, p: Partial<CampusRoom>) => setRooms(rooms.map((r) => (r.key === key ? { ...r, ...p } : r)));
  const input = (): CampusInput => ({
    ...info, hostel_type: hostel ? info.hostel_type : null, name: info.name.trim(), floors,
    rooms: rooms.map((r) => ({ id: r.id, floor: r.floor, name: cleanName(r.name), ...(hostel ? { beds: r.beds } : {}) })), // a college room's benches are set on its own page
  });

  const problem = (s: number) => {
    if (s === 0 && !info.name.trim()) return 'Enter the campus name.';
    if (s === 0 && info.phone && info.phone.length !== 10) return 'The mobile number must have 10 digits.';
    if (s === 1) {
      if (!rooms.length) return 'Add at least one room.';
      if (rooms.some((r) => !r.name.trim())) return 'Every room needs a name.';
      const seen = new Set<string>();
      for (const r of rooms) {
        const name = cleanName(r.name).toLowerCase();
        if (seen.has(name)) return `Two rooms are named ${r.name.trim()}. Give each room its own name.`;
        seen.add(name);
      }
    }
    return '';
  };
  const go = (to: number) => {
    for (let s = step; s < to; s++) {
      const p = problem(s);
      if (p) { setError(p); setStep(s); return; }
    }
    setError('');
    setStep(to);
  };
  const save = async () => {
    const p = problem(0) || problem(1);
    if (p) return setError(p);
    setBusy(true);
    setError('');
    try {
      onSaved(await saveCampus(branchId, input(), campus?.id));
    } catch (e: any) {
      setError(e?.message || 'Could not save the campus.');
      setBusy(false);
    }
  };

  const steps = hostel ? ['Details', 'Floors and rooms', 'Bed capacity'] : ['Details', 'Floors and rooms'];
  const last = steps.length - 1;
  const floorList = [...Array(floors).keys()];
  const stepButton = 'w-9 h-9 rounded-xl border border-[#ded9cf] bg-white inline-flex items-center justify-center text-slate-600 hover:text-[#a3161b] disabled:opacity-40';
  return (
    <div className="space-y-5 max-w-7xl mx-auto">
      <PageHead title={campus ? `Edit ${campus.name}` : 'Add campus'} sub={`Step ${step + 1} of ${steps.length} · ${steps[step]}`} onBack={step ? () => go(step - 1) : onCancel} />
      <ol className="flex flex-wrap gap-2">
        {steps.map((s, i) => (
          <li key={s}>
            <button type="button" onClick={() => go(i)} aria-current={i === step ? 'step' : undefined}
              className={`inline-flex items-center gap-2 px-4 py-2 rounded-xl border text-xs font-semibold ${i === step ? 'bg-[#a3161b] border-[#a3161b] text-white' : 'bg-white border-[#ded9cf] text-slate-600'}`}>
              {i < step ? <Check className="w-3.5 h-3.5 text-emerald-600" /> : `${i + 1}.`} {s}
            </button>
          </li>
        ))}
      </ol>

      {step === 0 && (
        <Card title="Campus details">
          <div className="grid sm:grid-cols-2 lg:grid-cols-3 gap-4">
            <label className="text-xs text-slate-500 lg:col-span-2">Campus name<input maxLength={80} value={info.name} onChange={(e) => setInfo({ ...info, name: e.target.value })} placeholder={hostel ? 'e.g. Boys hostel, A block' : 'e.g. Science block'} className={field} /></label>
            <label className="text-xs text-slate-500">Used for
              <select value={hostel ? info.hostel_type ?? 'BOYS' : 'COLLEGE'} className={field}
                onChange={(e) => setInfo(e.target.value === 'COLLEGE' ? { ...info, kind: 'COLLEGE' } : { ...info, kind: 'HOSTEL', hostel_type: e.target.value as HostelType })}>
                {(campus ? !hostel : kinds.includes('COLLEGE')) && <option value="COLLEGE">College</option>}
                {(campus ? hostel : kinds.includes('HOSTEL')) && <><option value="BOYS">Boys hostel</option><option value="GIRLS">Girls hostel</option></>}
              </select>
            </label>
            <label className="text-xs text-slate-500">Location or landmark<input maxLength={255} value={info.landmark} onChange={(e) => setInfo({ ...info, landmark: e.target.value })} placeholder="e.g. Behind the playground" className={field} /></label>
            <label className="text-xs text-slate-500">{hostel ? 'Warden' : 'Person in charge'}<input maxLength={128} value={info.in_charge} onChange={(e) => setInfo({ ...info, in_charge: e.target.value })} className={field} /></label>
            <label className="text-xs text-slate-500">Mobile<input inputMode="tel" value={info.phone} onChange={(e) => setInfo({ ...info, phone: e.target.value.replace(/\D/g, '').slice(0, 10) })} className={field} /></label>
          </div>
        </Card>
      )}

      {step === 1 && (
        <>
          <Card title="Total floors">
            <label className="block text-xs text-slate-500 max-w-xs">How many floors are in this building?<NumberBox label="Total floors" value={floors} min={1} max={MAX_FLOORS} onChange={changeFloors} /></label>
            <p className="mt-3 text-sm text-slate-700"><b>{floors}</b> floor{floors === 1 ? '' : 's'} · <b>{rooms.length}</b> room{rooms.length === 1 ? '' : 's'} in total</p>
          </Card>
          {floorList.map((f) => {
            const list = onFloor(rooms, f);
            const resize = (count: number) => setRooms(resizeFloor(rooms, f, count));
            return (
              <Card key={f} title={floorName(f)} right={
                <div className="flex items-center gap-2 text-xs text-slate-500">Rooms
                  <button type="button" disabled={!list.length} onClick={() => resize(list.length - 1)} className={stepButton} aria-label={`Remove the last room on ${floorName(f)}`}><Minus className="w-4 h-4" /></button>
                  <NumberBox label={`Rooms on ${floorName(f)}`} value={list.length} min={0} max={MAX_ROOMS} onChange={resize} className={`w-16 px-2 py-2 text-center font-semibold ${box}`} />
                  <button type="button" disabled={list.length >= MAX_ROOMS} onClick={() => resize(list.length + 1)} className={stepButton} aria-label={`Add a room on ${floorName(f)}`}><Plus className="w-4 h-4" /></button>
                </div>}>
                {list.length === 0 ? <p className="text-xs text-slate-500">No rooms on this floor.</p> : (
                  <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-5 gap-2.5">
                    {list.map((r) => (
                      <div key={r.key} className="flex items-center gap-1 rounded-xl border border-[#ece4da] bg-[#fffdf9] pl-3 pr-1 focus-within:border-[#c7222a]">
                        <input aria-label={`Name of ${r.name || 'room'}`} maxLength={64} value={r.name} onChange={(e) => patch(r.key, { name: e.target.value })} className="flex-1 min-w-0 py-2 bg-transparent text-sm font-semibold text-[#4a0709] outline-none" />
                        <button type="button" onClick={() => setRooms(rooms.filter((x) => x.key !== r.key))} aria-label={`Remove ${r.name || 'room'}`} className="p-1.5 text-slate-500 hover:text-red-600"><Trash2 className="w-3.5 h-3.5" /></button>
                      </div>
                    ))}
                  </div>
                )}
              </Card>
            );
          })}
        </>
      )}

      {step === 2 && (
        <>
          <Card title={hostel ? 'Beds in every room' : 'Benches in every room'}>
            <p className="text-xs text-slate-500 mb-3">Set one capacity for the whole building, then change any floor or room below.</p>
            <BulkCapacity kind={info.kind} start={rooms[0] ? capacityOf(rooms[0]) : BLANK_CAPACITY} of="every room" button="Apply to all rooms" onApply={(v) => setRooms(rooms.map((r) => ({ ...r, ...v })))} />
            <p className="mt-4 text-sm text-slate-700"><b>{rooms.length}</b> room{rooms.length === 1 ? '' : 's'} · <b>{campusSize(input())}</b> {hostel ? 'beds' : 'students seated'}</p>
          </Card>
          {floorList.filter((f) => onFloor(rooms, f).length).map((f) => {
            const list = onFloor(rooms, f);
            return (
              <Card key={f} title={`${floorName(f)} · ${list.reduce((a, r) => a + roomSize(info.kind, r), 0)} ${hostel ? 'beds' : 'seats'}`}
                right={<BulkCapacity key={JSON.stringify(capacityOf(list[0]))} kind={info.kind} start={capacityOf(list[0])} of={floorName(f)} button="Apply to floor" onApply={(v) => setRooms(rooms.map((r) => (r.floor === f ? { ...r, ...v } : r)))} />}>
                <div className="grid sm:grid-cols-2 lg:grid-cols-3 gap-3">
                  {list.map((r) => (
                    <div key={r.key} className="rounded-xl border border-[#ece4da] bg-[#fffdf9] p-3 space-y-2">
                      <p className="flex justify-between gap-2 text-sm"><b className="text-[#4a0709] truncate">{r.name}</b>{!hostel && <span className="text-xs text-slate-500 shrink-0">{roomSize(info.kind, r)} seats</span>}</p>
                      <CapacityFields kind={info.kind} value={capacityOf(r)} onChange={(v) => patch(r.key, v)} of={r.name} />
                    </div>
                  ))}
                </div>
              </Card>
            );
          })}
        </>
      )}

      {error && <p role="alert" className="rounded-xl bg-red-50 border border-red-200 px-4 py-3 text-sm text-red-700">{error}</p>}
      <div className="flex flex-wrap gap-3">
        {step > 0 && <button type="button" onClick={() => go(step - 1)} className={secondary}>Back</button>}
        {step < last
          ? <button type="button" onClick={() => go(step + 1)} className={primary}>Next</button>
          : <button type="button" disabled={busy} onClick={save} className={primary}>{busy ? 'Saving…' : 'Save campus'}</button>}
        <button type="button" onClick={onCancel} className={secondary}>Cancel</button>
      </div>
    </div>
  );
};
