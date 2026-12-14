import React, { useEffect, useState } from 'react';
import { apiFetch } from '../services/api';
import { ReportCardView } from './ReportCardView';

type Hit = { id: number; name: string; roll_number: number; section: string };

export const StudentReportPage: React.FC = () => {
  // 'checking' while we ask whether this account is a student; then 'mine' or 'staff'.
  const [mode, setMode] = useState<'checking' | 'mine' | 'staff'>('checking');
  const [query, setQuery] = useState('');
  const [hits, setHits] = useState<Hit[]>([]);
  const [searching, setSearching] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [selected, setSelected] = useState<Hit | null>(null);

  // A student account has its own report; any other account gets the staff search.
  useEffect(() => {
    let cancelled = false;
    apiFetch<any>('/exams/reports/me')
      .then(() => { if (!cancelled) setMode('mine'); })
      .catch(() => { if (!cancelled) setMode('staff'); });
    return () => { cancelled = true; };
  }, []);

  // Staff search: query the database as the user types (300 ms after the last keystroke).
  useEffect(() => {
    if (mode !== 'staff') return;
    const q = query.trim();
    if (!q) {
      setHits([]);
      setError(null);
      return;
    }
    let cancelled = false;
    setSearching(true);
    const timer = window.setTimeout(async () => {
      try {
        const res = await apiFetch<{ results: Hit[] }>(
          `/exams/reports/students?q=${encodeURIComponent(q)}`,
        );
        if (!cancelled) {
          setHits(res.results);
          setError(null);
        }
      } catch (err: any) {
        if (!cancelled) setError(err?.message || 'Search failed');
      } finally {
        if (!cancelled) setSearching(false);
      }
    }, 300);
    return () => {
      cancelled = true;
      window.clearTimeout(timer);
    };
  }, [query, mode]);

  if (mode === 'checking') {
    return <div className="p-4 text-slate-500">Loading report card…</div>;
  }

  if (mode === 'mine') {
    return (
      <div className="p-4">
        <ReportCardView />
      </div>
    );
  }

  return (
    <div className="p-4">
      <h1 className="mb-3 text-xl font-bold text-slate-900">Report Card</h1>

      <input
        value={query}
        onChange={(e) => setQuery(e.target.value)}
        placeholder="Type a name or roll number"
        className="mb-3 w-full max-w-md rounded border px-3 py-2"
      />

      {searching && <p className="mb-2 text-slate-500">Searching…</p>}
      {error && <p className="mb-2 text-red-700">Could not search: {error}</p>}

      {query.trim() && !searching && hits.length === 0 && !error && (
        <p className="mb-2 text-slate-500">No students match.</p>
      )}

      {hits.length > 0 && (
        <ul className="mb-4 max-w-md divide-y rounded border bg-white">
          {hits.map((h) => (
            <li key={h.id}>
              <button
                onClick={() => setSelected(h)}
                className={`flex w-full justify-between px-3 py-2 text-left hover:bg-slate-50 ${
                  selected?.id === h.id ? 'bg-amber-50 font-semibold' : ''
                }`}
              >
                <span>{h.name}</span>
                <span className="text-slate-500">Roll {h.roll_number} · {h.section}</span>
              </button>
            </li>
          ))}
        </ul>
      )}

      {selected && <ReportCardView studentId={String(selected.id)} />}
    </div>
  );
};
