import React, { useCallback, useEffect, useState } from 'react';
import { RefreshCw } from 'lucide-react';
import { useAuth } from '../context/AuthContext';
import { loadWorkspace } from './workspace';
import { useLatestRequest } from './latest';

/** Loads the Blueprint campuses before showing a screen that uses their rooms. */
export const CampusGate: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const { currentBranch, user } = useAuth();
  const role = String(user?.role || '');
  const branchId = currentBranch?.id || '';
  const [state, setState] = useState<'loading' | 'ready' | 'error'>('loading');
  const [error, setError] = useState('');
  const startLoad = useLatestRequest();
  const load = useCallback(async () => {
    const isCurrent = startLoad();
    setState('loading');
    try {
      await loadWorkspace(branchId, role);
      if (!isCurrent()) return;
      setState('ready');
    } catch (e: any) {
      if (!isCurrent()) return;
      setError(e?.message || 'Could not load the Blueprint.');
      setState('error');
    }
  }, [branchId, role, startLoad]);
  useEffect(() => { load(); }, [load]);

  if (state === 'ready') return <>{children}</>;
  if (state === 'loading') return <p className="py-16 text-center text-sm text-slate-500">Loading…</p>;
  return (
    <div className="py-16 text-center space-y-3">
      <p className="text-sm text-red-700 font-semibold">{error}</p>
      <button onClick={load} className="inline-flex items-center gap-2 px-4 py-2 rounded-xl bg-[#a3161b] text-white text-xs font-bold"><RefreshCw className="w-3.5 h-3.5" /> Try again</button>
    </div>
  );
};
