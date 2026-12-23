import React, { useState } from 'react';
import { BedDouble, Building2, Pencil, Plus, Trash2 } from 'lucide-react';
import { useAuth } from '../context/AuthContext';
import { showToast } from '../utils/toast';
import { Blueprint3D } from './Blueprint3D';
import { CampusForm } from './CampusForm';
import { CampusGate } from './CampusGate';
import { ClassroomPage } from './ClassroomPage';
import { Campus, CampusKind, CampusRoom, campusSize, deleteCampus, editableKinds, getCampuses, roomLabel, roomSize, setCampuses } from './campuses';
import { HallModel } from './ClassModel';
import { classroomsOf, floorName } from './classrooms';
import { loadPlan } from './examPlan';
import { usePS } from './persist';
import { Card, Empty, PageHead, PickCard, StatCard, TabBar } from './uiPeople';

const TABS: Record<string, CampusKind> = { Colleges: 'COLLEGE', Hostels: 'HOSTEL' };
const plural = (n: number, word: string, many = `${word}s`) => `${n} ${n === 1 ? word : many}`;
const typeLabel = (c: Campus) => (c.kind === 'COLLEGE' ? 'College' : c.hostel_type === 'GIRLS' ? 'Girls hostel' : 'Boys hostel');

export const BlueprintModule: React.FC<{ onExit: () => void }> = ({ onExit }) => <CampusGate><Campuses onExit={onExit} /></CampusGate>;

const Campuses: React.FC<{ onExit: () => void }> = ({ onExit }) => {
  const { user, currentBranch } = useAuth();
  const branchId = currentBranch?.id || '';
  const [list, setList] = useState<Campus[]>(() => getCampuses());
  const [tab, setTab] = usePS('blueprint', 'kind', 'Colleges');
  const [openId, setOpenId] = usePS<string>('blueprint', 'campus', '');
  const [roomId, setRoomId] = usePS<string>('blueprint', 'room', '');
  const [form, setForm] = useState<{ campus?: Campus } | null>(null);

  const editable = editableKinds(user?.role);
  const commit = (next: Campus[]) => {
    const sorted = [...next].sort((a, b) => a.name.localeCompare(b.name));
    setCampuses(sorted);
    setList(sorted);
  };
  const kind = TABS[tab] ?? 'COLLEGE';
  const open = list.find((c) => c.id === openId);

  if (form) {
    const saved = (c: Campus) => {
      commit([...list.filter((x) => x.id !== c.id), c]);
      setTab(c.kind === 'HOSTEL' ? 'Hostels' : 'Colleges');
      setOpenId(c.id);
      setForm(null);
      showToast(`${c.name} saved.`, 'success');
    };
    return <CampusForm branchId={branchId} kinds={editable} startKind={kind} campus={form.campus} onCancel={() => setForm(null)} onSaved={saved} />;
  }
  const room = open?.kind === 'COLLEGE' ? open.rooms.find((r) => r.id === roomId) : undefined;
  if (open && room) {
    return <ClassroomPage key={room.id} campus={open} room={room} canEdit={editable.includes('COLLEGE')} onBack={() => setRoomId('')}
      onHome={() => { setRoomId(''); setOpenId(''); }} onSaved={(c) => commit([...list.filter((x) => x.id !== c.id), c])} />;
  }
  if (open) {
    const remove = async () => {
      if (!window.confirm(`Delete ${open.name} and its ${plural(open.rooms.length, 'room')}?`)) return;
      try {
        await deleteCampus(open.id);
        commit(list.filter((x) => x.id !== open.id));
        setOpenId('');
        showToast(`${open.name} deleted.`, 'success');
      } catch (e: any) {
        showToast(e?.message || 'Could not delete the campus.', 'error');
      }
    };
    return <CampusPage campus={open} onBack={() => setOpenId('')} onRoom={setRoomId} onEdit={editable.includes(open.kind) ? () => setForm({ campus: open }) : undefined} onDelete={remove} />;
  }

  const shown = list.filter((c) => c.kind === kind);
  return (
    <div className="space-y-5 max-w-7xl mx-auto">
      <PageHead title="Blueprint" sub="Your college and hostel campuses, with their floors, rooms and capacity" onBack={onExit}
        right={editable.length > 0 && <button onClick={() => setForm({})} className="inline-flex items-center gap-1.5 px-4 py-2 rounded-xl bg-[#a3161b] text-white text-xs font-semibold hover:bg-[#8f1218]"><Plus className="w-4 h-4" />Add campus</button>} />
      <TabBar items={Object.keys(TABS)} value={tab} onChange={setTab} />
      {shown.length === 0 ? (
        <Card><Empty text={`No ${kind === 'HOSTEL' ? 'hostels' : 'colleges'} added yet.${editable.includes(kind) ? ' Press Add campus to add the first one.' : ''}`} /></Card>
      ) : (
        <div className="grid sm:grid-cols-2 lg:grid-cols-3 gap-4">
          {shown.map((c) => (
            <PickCard key={c.id} title={c.name} onClick={() => setOpenId(c.id)} badge={typeLabel(c)}
              icon={<span className="w-14 h-14 bg-[#fff1ef] text-[#a3161b] inline-flex items-center justify-center">{c.kind === 'HOSTEL' ? <BedDouble className="w-7 h-7" /> : <Building2 className="w-7 h-7" />}</span>}
              lines={[`${plural(c.floors, 'floor')} · ${plural(c.rooms.length, 'room')} · ${campusSize(c)} ${c.kind === 'HOSTEL' ? 'beds' : 'seats'}`, ...(c.landmark ? [c.landmark] : [])]} />
          ))}
        </div>
      )}
    </div>
  );
};

/** A small plan of the benches: one dot each, red when damaged. */
const BenchDots: React.FC<{ room: CampusRoom }> = ({ room: r }) => (
  <span aria-hidden className="grid gap-[3px] w-fit" style={{ gridAutoFlow: 'column', gridTemplateRows: `repeat(${Math.ceil((r.benches || 0) / (r.columns || 3))}, auto)` }}>
    {Array.from({ length: r.benches || 0 }, (_, i) => <i key={i} className={`w-3.5 h-1.5 rounded-[2px] ${r.damaged?.includes(i + 1) ? 'bg-[#b91c1c]' : 'bg-[#c9a678]'}`} />)}
  </span>
);

const CampusPage: React.FC<{ campus: Campus; onBack: () => void; onRoom: (id: string) => void; onEdit?: () => void; onDelete: () => void }> = ({ campus: c, onBack, onRoom, onEdit, onDelete }) => {
  const hostel = c.kind === 'HOSTEL';
  const benches = c.rooms.reduce((a, r) => a + (r.benches || 0), 0);
  const occupied = c.rooms.reduce((a, r) => a + (r.occupied || 0), 0);
  const floors = [...Array(c.floors).keys()];
  const sub = [typeLabel(c), c.landmark, c.in_charge && `${hostel ? 'Warden' : 'In charge'}: ${c.in_charge}`, c.phone].filter(Boolean).join(' · ');
  return (
    <div className="space-y-5 max-w-7xl mx-auto">
      <PageHead title={c.name} sub={sub} onBack={onBack} crumbs={[{ label: 'Blueprint', onClick: onBack }, { label: c.name }]}
        right={onEdit && <>
          <button onClick={onEdit} className="inline-flex items-center gap-1.5 px-4 py-2 rounded-xl bg-[#a3161b] text-white text-xs font-semibold hover:bg-[#8f1218]"><Pencil className="w-3.5 h-3.5" />Edit campus</button>
          <button onClick={onDelete} className="inline-flex items-center gap-1.5 px-4 py-2 rounded-xl border border-[#ded9cf] bg-white text-xs font-semibold text-slate-600 hover:text-red-600"><Trash2 className="w-3.5 h-3.5" />Delete</button>
        </>} />
      <div className="grid grid-cols-2 lg:grid-cols-4 gap-3">
        <StatCard label="Floors" value={c.floors} tone="slate" />
        <StatCard label="Rooms" value={c.rooms.length} tone="slate" />
        <StatCard label={hostel ? 'Beds in use' : 'Benches'} value={hostel ? occupied : benches} tone="gold" />
        <StatCard label={hostel ? 'Bed capacity' : 'Student capacity'} value={campusSize(c)} />
      </div>
      {floors.map((f) => {
        const rooms = c.rooms.filter((r) => r.floor === f);
        return (
          <Card key={f} title={floorName(f)} right={<span className="text-xs text-slate-500">{plural(rooms.length, 'room')} · {rooms.reduce((a, r) => a + roomSize(c.kind, r), 0)} {hostel ? 'beds' : 'seats'}</span>}>
            {rooms.length === 0 ? <p className="text-xs text-slate-500">No rooms on this floor.</p> : (
              <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-5 gap-2.5">
                {rooms.map((r) => hostel ? (
                  <div key={r.id} className="rounded-xl border border-[#ece4da] bg-[#fffdf9] p-3">
                    <b className="block text-sm text-[#4a0709] truncate" title={roomLabel(r.name)}>{roomLabel(r.name)}</b>
                    <span className="text-[11px] text-slate-500">{`${plural(r.beds || 0, 'bed')} · ${r.occupied || 0} in use`}</span>
                  </div>
                ) : (
                  <button key={r.id} type="button" onClick={() => onRoom(r.id!)} className="flex flex-col items-start gap-2 text-left rounded-xl border border-[#ece4da] bg-[#fffdf9] p-3 hover:border-[#a3161b] transition">
                    <b className="block w-full text-sm text-[#4a0709] truncate" title={roomLabel(r.name)}>{roomLabel(r.name)}</b>
                    <BenchDots room={r} />
                    <span className="text-[11px] text-slate-500">{Math.ceil((r.benches || 0) / (r.columns || 3))} rows × {r.columns || 3} columns · {roomSize(c.kind, r)} seats</span>
                    {!!r.damaged?.length && <span className="text-[11px] font-semibold text-red-700">{r.damaged.length} damaged</span>}
                  </button>
                ))}
              </div>
            )}
          </Card>
        );
      })}
      {hostel ? (
        <Card title="3D model">
          <Blueprint3D floors={floors.map((f) => ({
            name: floorName(f),
            boxes: c.rooms.filter((r) => r.floor === f).map((r) => ({ id: r.id!, label: r.name, sub: `${r.occupied || 0}/${r.beds}`, fill: (r.occupied || 0) / (r.beds || 1) })),
          }))} />
        </Card>
      ) : (
        <HallModel rooms={classroomsOf(c)} used={Object.fromEntries((loadPlan()?.roomIds || []).map((id) => [id, 'exam']))} title="3D model (green = hall used by the saved exam)" />
      )}
    </div>
  );
};
