import React, { Suspense, useState } from 'react';
import { X } from 'lucide-react';
import { lazyWithRetry } from '../utils/lazyWithRetry';
import { showToast } from '../utils/toast';
import { Campus, CampusRoom, roomLabel, saveBenches } from './campuses';
import { NumberBox, box } from './CampusForm';
import { floorName } from './classrooms';
import { Card, PageHead } from './uiPeople';

const ExamSeatingView3D = lazyWithRetry(() => import('../components/ExamSeatingView3D').then((m) => ({ default: m.ExamSeatingView3D })));
const MAX_BENCHES = 80; // the server checks the same limit

/** One classroom: its rows and columns of benches in 3D. Clicking a bench marks it damaged, or working again. */
export const ClassroomPage: React.FC<{ campus: Campus; room: CampusRoom; canEdit: boolean; onBack: () => void; onHome: () => void; onSaved: (c: Campus) => void }> = ({ campus, room, canEdit, onBack, onHome, onSaved }) => {
  const isSet = !!room.benches;
  const [columns, setColumns] = useState(isSet ? room.columns || 3 : 3);
  const rowsAtStart = isSet ? Math.ceil(room.benches! / (room.columns || 3)) : 5;
  const [rows, setRows] = useState(rowsAtStart);
  const [perBench, setPerBench] = useState(room.per_bench || 3);
  // Kept as "row-column", so a damaged bench stays in its place when rows or columns change.
  const [marks, setMarks] = useState<string[]>(() => (room.damaged || []).map((n) => `${((n - 1) % rowsAtStart) + 1}-${Math.floor((n - 1) / rowsAtStart) + 1}`));
  const [dirty, setDirty] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');

  const benches = rows * columns;
  const tooMany = benches > MAX_BENCHES;
  const damaged = marks.map((m) => m.split('-').map(Number)).filter(([r, c]) => r <= rows && c <= columns).map(([r, c]) => (c - 1) * rows + r).sort((a, b) => a - b);
  const change = (apply: () => void) => { apply(); setDirty(true); setError(''); };
  const toggle = (bench: number) => change(() => {
    const key = `${((bench - 1) % rows) + 1}-${Math.floor((bench - 1) / rows) + 1}`;
    setMarks((m) => (m.includes(key) ? m.filter((x) => x !== key) : [...m, key]));
  });
  const leave = (go: () => void) => { if (!dirty || window.confirm('Leave without saving the changes to this room?')) go(); };
  const save = async () => {
    setBusy(true);
    setError('');
    try {
      onSaved(await saveBenches(room.id!, { rows, columns, per_bench: perBench, damaged }));
      setDirty(false);
      showToast(`${roomLabel(room.name)} saved.`, 'success');
    } catch (e: any) {
      setError(e?.message || 'Could not save this room.');
    } finally {
      setBusy(false);
    }
  };

  const small = `w-20 px-3 py-2 text-center ${box}`;
  const label = 'inline-flex items-center gap-2 text-sm text-slate-600';
  return (
    <div className="space-y-5 max-w-7xl mx-auto">
      <PageHead title={roomLabel(room.name)} sub={`${campus.name} · ${floorName(room.floor)}`} onBack={() => leave(onBack)}
        crumbs={[{ label: 'Blueprint', onClick: () => leave(onHome) }, { label: campus.name, onClick: () => leave(onBack) }, { label: roomLabel(room.name) }]}
        right={canEdit && <button type="button" onClick={save} disabled={busy || tooMany || (!dirty && isSet)} className="px-5 py-2.5 rounded-xl bg-[#a3161b] text-white text-xs font-semibold disabled:opacity-40">{busy ? 'Saving…' : 'Save room'}</button>} />

      {!isSet && !canEdit ? (
        <Card><p className="py-8 text-center text-sm text-slate-500">The benches of this room are not set yet.</p></Card>
      ) : (
        <>
          <Card title="Rows and columns">
            {canEdit && (
              <div className="flex flex-wrap items-center gap-x-6 gap-y-3 mb-3">
                <label className={label}>Rows<NumberBox label="Rows" value={rows} min={1} max={20} onChange={(n) => change(() => setRows(n))} className={small} /></label>
                <label className={label}>Columns<NumberBox label="Columns" value={columns} min={1} max={10} onChange={(n) => change(() => setColumns(n))} className={small} /></label>
                <label className={label}>Students per bench
                  <select value={perBench} onChange={(e) => change(() => setPerBench(+e.target.value))} className={`px-3 py-2 ${box}`}>{[1, 2, 3].map((n) => <option key={n}>{n}</option>)}</select>
                </label>
              </div>
            )}
            <p className="text-sm text-slate-700">{rows} × {columns} = <b>{benches}</b> benches · <b>{damaged.length}</b> damaged · <b>{(benches - damaged.length) * perBench}</b> students can sit</p>
            {tooMany && <p role="alert" className="mt-2 text-sm font-semibold text-red-700">A room can have up to {MAX_BENCHES} benches. Use fewer rows or columns.</p>}
            {error && <p role="alert" className="mt-2 text-sm font-semibold text-red-700">{error}</p>}
          </Card>

          {!tooMany && (
            <Card title="Benches">
              {canEdit && <p className="text-xs text-slate-500 mb-3">Click a bench to mark it damaged. Click it again if it is working. Drag to turn the room and scroll to zoom.</p>}
              <Suspense fallback={<p className="py-16 text-center text-sm text-slate-500">Loading the 3D room…</p>}>
                <ExamSeatingView3D benches={benches} columns={columns} seatsPerBench={perBench} seats={[]} damaged={damaged} showAttendance={false} onBenchClick={canEdit ? toggle : undefined} emptyLabel="Working" open heightPx={520} />
              </Suspense>
              {damaged.length > 0 && (
                <div className="mt-4">
                  <p className="text-xs font-semibold text-slate-700 mb-2">Damaged benches (row 1 is nearest the board; benches are numbered down each column)</p>
                  <ul className="flex flex-wrap gap-2">
                    {damaged.map((n) => {
                      const place = `Row ${((n - 1) % rows) + 1}, column ${Math.floor((n - 1) / rows) + 1}`;
                      return (
                        <li key={n} className="inline-flex items-center gap-1.5 rounded-full bg-red-50 border border-red-200 px-3 py-1.5 text-xs font-semibold text-red-700">
                          {place}
                          {canEdit && <button type="button" onClick={() => toggle(n)} aria-label={`${place} is working`} title="Mark as working"><X className="w-3.5 h-3.5" /></button>}
                        </li>
                      );
                    })}
                  </ul>
                </div>
              )}
            </Card>
          )}
        </>
      )}
    </div>
  );
};
