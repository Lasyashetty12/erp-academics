// Saved timetable versions. Shared by the Timetable page and the Timetable generator.
// One version is live. Lock it to stop changes. Any other version can be made live, viewed, edited, renamed or deleted.
import React, { useEffect, useState } from 'react';
import { Card, Empty } from './ui';
import { VersionRow, getVersions, renameVersion, versionAction } from './timetableApi';

export const VersionsCard: React.FC<{ onView: (id: number) => void; onEdit?: (id: number) => void; onChanged?: () => void; reloadKey?: number }> = ({ onView, onEdit, onChanged, reloadKey = 0 }) => {
  const [rows, setRows] = useState<VersionRow[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [tick, setTick] = useState(0);
  const [busy, setBusy] = useState(false);
  const [note, setNote] = useState('');
  const [editing, setEditing] = useState<{ id: number; label: string } | null>(null);
  const [deleting, setDeleting] = useState<{ id: number; label: string } | null>(null);
  const [typed, setTyped] = useState('');

  useEffect(() => {
    let live = true;
    setError(null);
    getVersions()
      .then((d) => { if (live) setRows(d); })
      .catch((e: Error) => { if (live) setError(e.message || 'Could not load versions'); });
    return () => { live = false; };
  }, [reloadKey, tick]);

  const when = (iso: string) => new Date(iso).toLocaleString('en-IN', { dateStyle: 'medium', timeStyle: 'short' });
  const live = rows?.find((v) => v.is_live) ?? null;
  const locked = !!live?.is_frozen;

  const run = async (fn: () => Promise<unknown>, ok: string) => {
    setBusy(true);
    setNote('');
    try {
      await fn();
      setNote(ok);
      setTick((t) => t + 1);
      onChanged?.();
    } catch (e) {
      setNote((e as Error).message || 'Could not change the version');
    } finally {
      setBusy(false);
    }
  };

  const toggleLock = () => {
    if (!live) return;
    run(
      () => versionAction(live.id, locked ? 'unfreeze' : 'freeze'),
      locked ? 'Unlocked. The live timetable can be changed now.' : 'Locked. The live timetable cannot be changed until you unlock it.',
    );
  };

  const makeLive = (v: VersionRow) => {
    if (!window.confirm(`Make "${v.label || 'this timetable'}" the live timetable? The current live timetable will be replaced.`)) return;
    run(async () => {
      if (live?.is_frozen) await versionAction(live.id, 'unfreeze');
      await versionAction(v.id, 'activate');
    }, `Now live: ${v.label}`);
  };

  const saveName = () => {
    if (!editing || !editing.label.trim()) return;
    const id = editing.id;
    const label = editing.label.trim();
    run(() => renameVersion(id, label), 'Renamed.').then(() => setEditing(null));
  };

  const confirmDelete = () => {
    if (!deleting || typed !== 'DELETE') return;
    const id = deleting.id;
    const label = deleting.label;
    run(() => versionAction(id, 'delete'), `Deleted: ${label}`).then(() => { setDeleting(null); setTyped(''); });
  };

  return (
    <Card title="Saved timetable versions">
      {live && (
        <div className="text-xs mb-3 flex flex-wrap items-center gap-2">
          <span className="font-semibold text-slate-900">Live: {live.label || 'Untitled timetable'}</span>
          <span className={`rounded-full px-2 py-0.5 text-[11px] font-semibold ${locked ? 'bg-slate-100 text-slate-700' : 'bg-emerald-50 text-emerald-800'}`}>{locked ? 'Locked' : 'Editable'}</span>
          <button disabled={busy} onClick={toggleLock} className="font-semibold text-[#a3161b] disabled:opacity-40">{locked ? 'Unlock' : 'Lock'}</button>
        </div>
      )}
      {note && <p className="text-xs text-slate-600 mb-2">{note}</p>}
      {error && <Empty text={`Could not load versions: ${error}`} />}
      {rows && rows.length === 0 && <Empty text="No saved timetables yet. Allocate a timetable in the generator and save it to create one." />}
      {rows && rows.length > 0 && (
        <div className="overflow-x-auto">
          <table className="w-full text-sm">
            <thead>
              <tr className="text-left text-xs text-slate-500 border-b border-[#f0ebe4]">
                <th className="py-2 pr-3">Name</th><th className="pr-3">Saved on</th><th className="pr-3 text-right">Periods</th><th className="pr-3">Status</th><th className="pr-3">Actions</th>
              </tr>
            </thead>
            <tbody>
              {rows.map((v) => {
                const isEditing = editing?.id === v.id;
                return (
                  <tr key={v.id} className="border-t border-[#f7f3ee] align-top">
                    <td className="py-2 pr-3 min-w-[12rem]">
                      {isEditing ? (
                        <span className="flex gap-2">
                          <input autoFocus value={editing.label} onChange={(e) => setEditing({ id: v.id, label: e.target.value })}
                            onKeyDown={(e) => { if (e.key === 'Enter') saveName(); if (e.key === 'Escape') setEditing(null); }}
                            className="w-full px-2 py-1 text-sm rounded-lg border border-[#ded9cf] bg-white" maxLength={120} />
                          <button disabled={busy} onClick={saveName} className="text-xs font-semibold text-slate-700 disabled:opacity-40">Save</button>
                          <button onClick={() => setEditing(null)} className="text-xs text-slate-500">Cancel</button>
                        </span>
                      ) : <span className="font-semibold text-slate-900">{v.label || 'Untitled timetable'}</span>}
                    </td>
                    <td className="pr-3 whitespace-nowrap">{when(v.created_at)}</td>
                    <td className="pr-3 text-right">{v.entry_count}</td>
                    <td className="pr-3 whitespace-nowrap">
                      {v.is_live ? <span className="text-[11px] font-semibold text-emerald-800 bg-emerald-50 rounded-full px-2 py-0.5">Live</span> : <span className="text-[11px] text-slate-400">Saved</span>}
                    </td>
                    <td className="pr-3">
                      <div className="flex flex-wrap gap-x-3 gap-y-1 text-[11px] font-semibold">
                        <button onClick={() => onView(v.id)} className="text-slate-700">View</button>
                        {onEdit && <button onClick={() => onEdit(v.id)} className="text-slate-700">Edit</button>}
                        <button disabled={busy} onClick={() => setEditing({ id: v.id, label: v.label })} className="text-slate-700 disabled:opacity-40">Rename</button>
                        {!v.is_live && <button disabled={busy} onClick={() => makeLive(v)} className="text-[#a3161b] disabled:opacity-40">Make live</button>}
                        <button disabled={busy || v.is_live} title={v.is_live ? 'Make another version live before deleting this one' : undefined}
                          onClick={() => { setDeleting({ id: v.id, label: v.label || 'Untitled timetable' }); setTyped(''); }}
                          className="text-red-700 disabled:opacity-40">Delete</button>
                      </div>
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      )}
      {deleting && (
        <div className="mt-4 rounded-xl border border-red-200 bg-red-50 p-3 text-xs text-red-900 space-y-2">
          <p>Delete <b>{deleting.label}</b>? This cannot be undone. Type <b>DELETE</b> to confirm.</p>
          <div className="flex flex-wrap items-center gap-2">
            <input value={typed} onChange={(e) => setTyped(e.target.value)} placeholder="DELETE" autoFocus
              className="w-40 px-2 py-1.5 text-sm rounded-lg border border-red-300 bg-white" />
            <button disabled={busy || typed !== 'DELETE'} onClick={confirmDelete} className="px-3 py-1.5 rounded-lg bg-red-700 text-white font-semibold disabled:opacity-40">Delete timetable</button>
            <button onClick={() => { setDeleting(null); setTyped(''); }} className="font-semibold text-slate-700">Cancel</button>
          </div>
        </div>
      )}
    </Card>
  );
};
