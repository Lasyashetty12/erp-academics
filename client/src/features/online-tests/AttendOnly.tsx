// A test opened from a shared link: the student sees the test and nothing else. No menu, no other screens; when they are
// done (or cannot open it) the only way out is to sign out.
import { LogOut } from 'lucide-react';
import { useAuth } from '../../context/AuthContext';
import { TakeTest } from './TakeTest';

export const ATTEND_KEY = 'attend-only';

export function AttendOnly({ testId }: { testId: number }) {
  const { logout } = useAuth();
  const finish = () => { try { sessionStorage.removeItem(ATTEND_KEY); sessionStorage.removeItem('attend-test'); } catch { /* ignore */ } logout(); };
  return (
    <div className="min-h-[100dvh] bg-[#f7f5f1]">
      <header className="flex items-center justify-between gap-3 border-b border-[#e6e0d6] bg-[#fffdf8] px-4 py-3 sm:px-6">
        <div className="flex items-center gap-3">
          <img src="/logo-sm.png" alt="" width="36" height="36" className="rounded-full" />
          <span className="text-sm font-bold text-slate-900">Manchester PU College · Test</span>
        </div>
        <button onClick={finish} className="inline-flex items-center gap-2 rounded-xl border border-[#ded9cf] bg-white px-3 py-2 text-xs font-semibold text-slate-700"><LogOut className="h-4 w-4" /> Sign out</button>
      </header>
      <main className="mx-auto max-w-6xl p-4 sm:p-6">
        <TakeTest testId={testId} onBack={finish} backLabel="Finish and sign out" />
      </main>
    </div>
  );
}
