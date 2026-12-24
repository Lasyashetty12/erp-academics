import React, { useEffect, useState } from 'react';
import { apiFetch } from '../services/api';
import { StudentAttendanceView } from './StudentAttendanceView';
import { Card, Empty } from '../academic/ui';
import { TestResultsOnly } from './TestResultsOnly';

interface Child { id: string; name: string; section: string; roll: string }

const useChildren = () => {
  const [kids, setKids] = useState<Child[] | null>(null);
  const [pick, setPick] = useState('');
  useEffect(() => { apiFetch<{ children: Child[] }>('/gate-pass/my-children').then((r) => { setKids(r.children); setPick(r.children[0]?.id ?? ''); }).catch(() => setKids([])); }, []);
  return { kids, pick, setPick };
};

const Picker: React.FC<{ kids: Child[]; pick: string; onPick: (id: string) => void }> = ({ kids, pick, onPick }) => (
  kids.length > 1 ? (
    <select value={pick} onChange={(e) => onPick(e.target.value)} className="px-3 py-2 rounded-xl border border-[#ded9cf] bg-white text-sm font-semibold">
      {kids.map((c) => <option key={c.id} value={c.id}>{c.name} · {c.section}</option>)}
    </select>
  ) : null
);

/** A parent sees only their own child's attendance. */
export const ParentAttendance: React.FC = () => {
  const { kids, pick, setPick } = useChildren();
  if (kids === null) return <Card><p className="py-8 text-center text-sm text-slate-500">Loading…</p></Card>;
  if (!kids.length) return <Card><Empty text="No student is linked to your account yet. Ask the college office to check the parent phone number on your child's record." /></Card>;
  return <div className="space-y-4"><div className="flex items-center gap-3"><Picker kids={kids} pick={pick} onPick={setPick} />{kids.length === 1 && <span className="text-sm font-semibold text-slate-700">{kids[0].name} · {kids[0].section}</span>}</div><StudentAttendanceView key={pick} studentId={pick} /></div>;
};

/** A parent sees the marks and rank of their child's tests, nothing more. */
export const ParentResults: React.FC = () => {
  const { kids, pick, setPick } = useChildren();
  if (kids === null) return <Card><p className="py-8 text-center text-sm text-slate-500">Loading…</p></Card>;
  if (!kids.length) return <Card><Empty text="No student is linked to your account yet." /></Card>;
  return <div className="space-y-4"><div className="flex items-center gap-3"><Picker kids={kids} pick={pick} onPick={setPick} />{kids.length === 1 && <span className="text-sm font-semibold text-slate-700">{kids[0].name} · {kids[0].section}</span>}</div><TestResultsOnly key={pick} studentId={pick} /></div>;
};
