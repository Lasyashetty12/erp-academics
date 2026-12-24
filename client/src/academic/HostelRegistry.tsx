import React, { useEffect, useMemo, useState } from 'react';
import { usePS } from './persist';
import { useAuth } from '../context/AuthContext';
import { BLOCKS, BlockDef, Student, allStudents, bedName, blockCapacity, blockRooms, sectionById } from './sampleData';
import { HostelPlan, PlanFloor } from './HostelPlan';
import { saveHostelPlacements, onSynced } from './workspace';
import { Avatar, Card, Chip, Empty, PageHead, Pill, StatCard, TabBar } from './uiPeople';
import { RealStudentProfileView } from './StudentsAcademic';
import { apiFetch } from '../services/api';
import { showToast } from '../utils/toast';

type Nav = { v: 'list' } | { v: 'stu'; id: string } | { v: 'allocate'; id: string };

const Select: React.FC<{ label: string; value: string; onChange: (v: string) => void; options: [string, string][] }> = ({ label, value, onChange, options }) => (
  <label className="text-[11px] font-semibold text-slate-500">{label}
    <select value={value} onChange={(e) => onChange(e.target.value)} className="mt-1 block px-3 py-2 rounded-xl border border-[#ded9cf] bg-white text-xs font-semibold text-slate-800">
      {options.map(([v, l]) => <option key={v} value={v}>{l}</option>)}
    </select>
  </label>
);

/** Hostel residents for the warden and head warden, in the same cards and profile as the admin's Students screen. */
export const HostelRegistry: React.FC<{ onExit: () => void }> = ({ onExit }) => {
  const { user } = useAuth();
  const head = user?.role === 'HEAD_WARDEN';
  const [nav, setNav] = usePS<Nav>('hostel-registry', 'nav', { v: 'list' });
  const [, tick] = useState(0);
  useEffect(() => onSynced(() => tick((n) => n + 1)), []);
  const [view, setView] = usePS<string>('hostel-registry', 'tab', 'Students');

  const [std, setStd] = useState('ALL');
  const [sec, setSec] = useState('ALL');
  const [batch, setBatch] = useState('ALL');
  const [room, setRoom] = useState<'ALL' | 'ASSIGNED' | 'UNASSIGNED'>('ALL');
  const [q, setQ] = useState('');

  const residents = allStudents().filter((s) => s.boarder && s.active);
  // The filters list only what the registry really has: classes, sections and batches of the residents.
  const secs = useMemo(() => {
    const m = new Map<string, NonNullable<ReturnType<typeof sectionById>>>();
    residents.forEach((s) => { const d = sectionById(s.sectionId); if (d) m.set(d.id, d); });
    return [...m.values()];
  }, [residents.length]); // eslint-disable-line react-hooks/exhaustive-deps
  const stds = [...new Set(secs.map((s) => s.std))];
  const secsShown = secs.filter((s) => std === 'ALL' || s.std === std);
  const batches = [...new Set(secs.filter((s) => std === 'ALL' || s.std === std).map((s) => s.batch))];

  const shown = residents.filter((s) => {
    const d = sectionById(s.sectionId);
    if (std !== 'ALL' && d?.std !== std) return false;
    if (sec !== 'ALL' && s.sectionId !== sec) return false;
    if (batch !== 'ALL' && d?.batch !== batch) return false;
    if (room === 'ASSIGNED' && !s.hostel) return false;
    if (room === 'UNASSIGNED' && s.hostel) return false;
    const n = q.trim().toLowerCase();
    return !n || s.name.toLowerCase().includes(n) || s.roll.toLowerCase().includes(n);
  });
  const assigned = residents.filter((s) => s.hostel).length;

  if (nav.v === 'stu' || nav.v === 'allocate') {
    const s = residents.find((x) => x.id === nav.id) || allStudents().find((x) => x.id === nav.id) || null;
    if (nav.v === 'allocate' && s) return <Allocate student={s} onBack={() => setNav({ v: 'stu', id: s.id })} onDone={() => setNav({ v: 'stu', id: s.id })} />;
    return (
      <RealStudentProfileView
        studentId={nav.id}
        canEdit={false}
        onBack={() => setNav({ v: 'list' })}
        onHome={() => setNav({ v: 'list' })}
        onClass={() => setNav({ v: 'list' })}
        onSection={() => setNav({ v: 'list' })}
        tabs={head ? ['Personal Details', 'Documents', 'Test Analysis', 'Marks'] : ['Personal Details']}
        hostelSlot={s && (
          <div className="space-y-4">
            <RoomCard student={s} canAllocate={head} onAllocate={() => setNav({ v: 'allocate', id: s.id })} />
            {head && <ParentLink student={s} onLinked={() => tick((n) => n + 1)} />}
          </div>
        )}
      />
    );
  }

  return (
    <div className="space-y-6 max-w-7xl mx-auto">
      <PageHead title="Hostel students" sub={`${residents.length} residents · ${assigned} with a room · ${residents.length - assigned} without`} onBack={onExit} />
      <TabBar items={['Students', 'Room record']} value={view} onChange={setView} />
      {view === 'Room record' && <RoomRecord onOpen={(id) => setNav({ v: 'stu', id })} />}
      {view === 'Students' && (
        <>
          <div className="grid grid-cols-3 gap-3">
            <StatCard label="Residents" value={residents.length} tone="slate" />
            <StatCard label="Room assigned" value={assigned} tone="green" onClick={() => setRoom('ASSIGNED')} />
            <StatCard label="Not assigned" value={residents.length - assigned} tone="gold" onClick={() => setRoom('UNASSIGNED')} />
          </div>
          <div className="flex flex-wrap items-end gap-3 rounded-2xl border border-[#ece4da] bg-white p-3">
            <Select label="Class" value={std} onChange={(v) => { setStd(v); setSec('ALL'); setBatch('ALL'); }} options={[['ALL', 'All classes'], ...stds.map((x) => [x, `${x}${/^\d/.test(x) ? 'th' : ''}` as string] as [string, string])]} />
            <Select label="Section" value={sec} onChange={setSec} options={[['ALL', 'All sections'], ...secsShown.map((x) => [x.id, x.title] as [string, string])]} />
            <Select label="Batch" value={batch} onChange={setBatch} options={[['ALL', 'All batches'], ...batches.map((x) => [x, x] as [string, string])]} />
            <Select label="Room" value={room} onChange={(v) => setRoom(v as typeof room)} options={[['ALL', 'All'], ['ASSIGNED', 'Assigned'], ['UNASSIGNED', 'Unassigned']]} />
            <input value={q} onChange={(e) => setQ(e.target.value)} placeholder="Search name or register number" className="ml-auto w-full sm:w-64 px-3.5 py-2 text-sm rounded-xl border border-[#ded9cf] bg-white outline-none focus:border-[#c7222a]" />
          </div>
          {shown.length === 0 ? <Empty text="No hostel students match these filters." /> : (
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
              {shown.map((s, i) => (
                <button key={s.id} onClick={() => setNav({ v: 'stu', id: s.id })} className="mt-tile-card text-left rounded-2xl border border-[#ece4da] bg-white p-3 flex items-center gap-3 hover:border-[#d9a85a] transition">
                  <span className="w-7 text-xs font-semibold text-slate-500 text-right shrink-0">{i + 1}.</span>
                  <Avatar name={s.name} pid={s.id} size={52} square />
                  <span className="min-w-0 flex-1">
                    <span className="block text-sm font-semibold text-slate-900 truncate">{s.name}</span>
                    <span className="block text-xs text-slate-500">Roll Number: {s.roll}</span>
                    <span className="block text-[11px] text-slate-500 truncate">{sectionById(s.sectionId)?.title}</span>
                  </span>
                  {s.hostel ? <Pill tone="green">{s.hostel.room.replace(/^Room\s*/i, 'Rm ')}</Pill> : <Pill tone="amber">No room</Pill>}
                </button>
              ))}
            </div>
          )}
        </>
      )}
    </div>
  );
};

const RoomCard: React.FC<{ student: Student; canAllocate: boolean; onAllocate: () => void }> = ({ student: s, canAllocate, onAllocate }) => (
  <Card title="Hostel room" right={canAllocate ? <button onClick={onAllocate} className="px-3.5 py-2 rounded-xl bg-[#a3161b] text-white text-xs font-semibold">{s.hostel ? 'Change room' : 'Allocate room'}</button> : undefined}>
    {s.hostel ? (
      <p className="text-sm text-slate-800"><b>{s.hostel.block}</b> · {s.hostel.floor} · <b>{s.hostel.room}</b> · {s.hostel.bed}<span className="block text-xs text-slate-500 mt-0.5">Warden {s.warden?.name || '-'}</span></p>
    ) : <p className="text-sm text-slate-600">No room allocated yet.{canAllocate ? '' : ' The head warden allocates rooms.'}</p>}
  </Card>
);

/** The parent's sign-in account that may ask for this student's outpass. */
const ParentLink: React.FC<{ student: Student; onLinked: () => void }> = ({ student, onLinked }) => {
  const [name, setName] = useState(student.parentUser || '');
  const [busy, setBusy] = useState(false);
  const save = async () => {
    setBusy(true);
    try {
      const r = await apiFetch<{ parent: string | null }>(`/hostel/students/${student.id}/parent`, { method: 'POST', body: JSON.stringify({ username: name.trim() }) });
      student.parentUser = r.parent || '';
      showToast(r.parent ? `Linked to parent account ${r.parent}.` : 'Parent account unlinked.', 'success');
      onLinked();
    } catch (e) { showToast((e as Error).message || 'Could not link', 'error'); } finally { setBusy(false); }
  };
  return (
    <Card title="Parent account" right={student.parentUser ? <Pill tone="green">Linked</Pill> : <Pill tone="amber">Not linked</Pill>}>
      <div className="flex flex-wrap items-center gap-2">
        <input value={name} onChange={(e) => setName(e.target.value)} placeholder="Parent's username" className="w-64 px-3.5 py-2 text-sm rounded-xl border border-[#ded9cf] bg-white outline-none focus:border-[#c7222a]" />
        <button disabled={busy} onClick={save} className="px-4 py-2 rounded-xl bg-[#a3161b] text-white text-xs font-semibold disabled:opacity-40">{name.trim() ? 'Link' : 'Unlink'}</button>
      </div>
      <p className="mt-2 text-xs text-slate-500">Only this parent can ask for an outpass for {student.name}.</p>
    </Card>
  );
};

// ---------- allocate: the hostel blueprint opens, pick a room and a free bed ----------
const Allocate: React.FC<{ student: Student; onBack: () => void; onDone: () => void }> = ({ student, onBack, onDone }) => {
  const blocks = BLOCKS.filter((b) => b.gender === student.gender);
  const [bid, setBid] = useState(student.hostel?.campusId && blocks.find((b) => b.id === student.hostel!.campusId) ? student.hostel!.campusId! : blocks[0]?.id);
  const [sel, setSel] = useState<string | null>(null);
  const block: BlockDef | undefined = blocks.find((b) => b.id === bid);
  const rooms = useMemo(() => (block ? blockRooms(block) : []), [block]);
  const people = (label: string) => allStudents().filter((x) => x.hostel?.block === block?.name && x.hostel?.room === label);
  const floors: PlanFloor[] = useMemo(() => (block ? block.floors.map((f, fi) => ({ name: f.name, rooms: rooms.filter((r) => r.floorIdx === fi).map((r) => ({ id: r.label, label: r.label, beds: r.share, used: people(r.label).length })) })) : []), [block, rooms]); // eslint-disable-line react-hooks/exhaustive-deps
  const room = rooms.find((r) => r.label === sel) || null;
  const here = room ? people(room.label) : [];

  const place = (position: number) => {
    if (!room || !block || !room.id) { showToast('This room is not saved on the server yet. Open Blueprint and save the hostel first.', 'error'); return; }
    student.hostel = { block: block.name, floor: room.floor, room: room.label, bed: bedName(room.share, position), campusId: block.id, roomId: room.id, position };
    student.warden = { name: block.warden.name, phone: block.warden.phone };
    saveHostelPlacements([student]);
    showToast(`${student.name} is in ${room.label}.`, 'success');
    onDone();
  };

  if (blocks.length === 0) return (
    <div className="space-y-5 max-w-7xl mx-auto"><PageHead title={`Allocate room · ${student.name}`} onBack={onBack} /><Empty text={`There is no ${student.gender === 'Male' ? "boys'" : "girls'"} hostel in the Blueprint yet.`} /></div>
  );
  return (
    <div className="space-y-5 max-w-7xl mx-auto">
      <PageHead title={`Allocate room · ${student.name}`} sub={`${sectionById(student.sectionId)?.title} · ${student.gender === 'Male' ? 'Boys' : 'Girls'} hostel blocks`} onBack={onBack} />
      <div className="flex flex-wrap gap-2">{blocks.map((b) => <Chip key={b.id} active={bid === b.id} onClick={() => { setBid(b.id); setSel(null); }}>{b.name}</Chip>)}</div>
      {block && (
        <div className="grid lg:grid-cols-[1fr_320px] gap-5 items-start">
          <Card title={block.name} right={<span className="text-[11px] text-slate-500">{blockCapacity(block) - rooms.reduce((a, r) => a + people(r.label).length, 0)} beds free · tap a room</span>}>
            <HostelPlan floors={floors} selected={sel} onSelect={setSel} />
          </Card>
          <Card title={room ? `${room.label} · ${room.floor}` : 'Choose a room'}>
            {!room ? <p className="text-sm text-slate-500">Select a room on the plan, then a free bed.</p> : (
              <div className="space-y-2">
                {Array.from({ length: room.share }).map((_, i) => {
                  const p = here.find((x) => x.hostel?.position === i) ?? (here.length === room.share ? here[i] : undefined);
                  const mine = p?.id === student.id;
                  return (
                    <div key={i} className="flex items-center gap-3 p-2 rounded-xl border border-[#ece4da]">
                      {p ? <Avatar name={p.name} pid={p.id} size={36} /> : <span className="w-9 h-9 rounded-full border-2 border-dashed border-slate-300" />}
                      <span className="min-w-0 flex-1 text-xs"><b className="block text-slate-900 truncate">{p ? (mine ? `${p.name} (this student)` : p.name) : 'Free'}</b><span className="text-slate-500">{bedName(room.share, i)}</span></span>
                      {!p && <button onClick={() => place(i)} className="px-3 py-1.5 rounded-lg bg-[#a3161b] text-white text-[11px] font-semibold">Put here</button>}
                    </div>
                  );
                })}
              </div>
            )}
          </Card>
        </div>
      )}
    </div>
  );
};

// ---------- record: block by block, floor by floor, room by room ----------
const RoomRecord: React.FC<{ onOpen: (id: string) => void }> = ({ onOpen }) => {
  const all = allStudents();
  const [bid, setBid] = useState(BLOCKS[0]?.id);
  if (BLOCKS.length === 0) return <Empty text="No hostel blocks yet. Add a hostel in Blueprint first." />;
  const block = BLOCKS.find((b) => b.id === bid) || BLOCKS[0];
  const rooms = blockRooms(block);
  const at = (label: string) => all.filter((x) => x.hostel?.block === block.name && x.hostel?.room === label);
  const used = rooms.reduce((a, r) => a + at(r.label).length, 0);
  return (
    <div className="space-y-4">
      <div className="flex flex-wrap gap-2">{BLOCKS.map((b) => <Chip key={b.id} active={block.id === b.id} onClick={() => setBid(b.id)}>{b.name} ({b.gender === 'Male' ? 'Boys' : 'Girls'})</Chip>)}</div>
      <div className="grid grid-cols-3 gap-3">
        <StatCard label="Rooms" value={rooms.length} tone="slate" />
        <StatCard label="Beds" value={blockCapacity(block)} tone="slate" />
        <StatCard label="Occupied" value={used} suffix={`of ${blockCapacity(block)}`} tone="green" />
      </div>
      {block.floors.map((f, fi) => (
        <Card key={f.name} title={`${block.name} · ${f.name}`}>
          <div className="grid sm:grid-cols-2 lg:grid-cols-3 gap-3">
            {rooms.filter((r) => r.floorIdx === fi).map((r) => {
              const ps = at(r.label);
              return (
                <div key={r.label} className="rounded-xl border border-[#ece4da] p-3">
                  <p className="flex justify-between text-xs"><b className="text-slate-900">{r.label}</b><span className="text-slate-500">{ps.length}/{r.share} beds</span></p>
                  <ul className="mt-2 space-y-1">
                    {ps.map((p) => <li key={p.id}><button onClick={() => onOpen(p.id)} className="text-[11px] text-slate-700 hover:text-[#a3161b] text-left">{p.name} <span className="text-slate-400">· {p.hostel?.bed}</span></button></li>)}
                    {Array.from({ length: r.share - ps.length }).map((_, i) => <li key={`f${i}`} className="text-[11px] text-slate-400">Free bed</li>)}
                  </ul>
                </div>
              );
            })}
          </div>
        </Card>
      ))}
    </div>
  );
};
