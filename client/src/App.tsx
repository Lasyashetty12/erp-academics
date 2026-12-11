import { useState } from 'react';
import { useAuth, type Role } from './context/AuthContext';
import { LoginPage } from './pages/LoginPage';
import { TimetablePage } from './pages/TimetablePage';
import { AttendancePage } from './pages/AttendancePage';
import { MyAttendancePage } from './pages/MyAttendancePage';
import { ExamsPage } from './pages/ExamsPage';
import { Button } from './components/ui';

type Tab = 'timetable' | 'attendance' | 'my-attendance' | 'exams';

const TABS: Array<{ id: Tab; label: string; roles: Role[] | 'all' }> = [
  { id: 'timetable', label: 'Timetable', roles: 'all' },
  { id: 'attendance', label: 'Mark attendance', roles: ['ADMIN', 'PRINCIPAL', 'TEACHER'] },
  { id: 'my-attendance', label: 'My attendance', roles: ['STUDENT'] },
  { id: 'exams', label: 'Exams', roles: 'all' }
];

export function App() {
  const { user, loading, logout } = useAuth();
  const [tab, setTab] = useState<Tab | null>(null);

  if (loading) return <div className="p-8 text-sm text-slate-500">Loading...</div>;
  if (!user) return <LoginPage />;

  const visible = TABS.filter((t) => t.roles === 'all' || t.roles.includes(user.role));
  const active = visible.find((t) => t.id === tab)?.id ?? visible[0]?.id;

  return (
    <div className="min-h-screen">
      <header className="flex items-center justify-between border-b bg-white px-6 py-3">
        <div>
          <div className="font-semibold">SIR MV Campus ERP</div>
          <div className="text-xs text-slate-500">
            {user.full_name} · {user.role.toLowerCase()}
          </div>
        </div>
        <Button variant="secondary" onClick={() => void logout()}>
          Sign out
        </Button>
      </header>
      <nav className="flex gap-1 border-b bg-white px-6">
        {visible.map((t) => (
          <button
            key={t.id}
            onClick={() => setTab(t.id)}
            className={`border-b-2 px-3 py-2 text-sm ${
              active === t.id ? 'border-indigo-600 font-medium text-indigo-700' : 'border-transparent text-slate-600'
            }`}
          >
            {t.label}
          </button>
        ))}
      </nav>
      <main className="mx-auto max-w-6xl p-6">
        {active === 'timetable' && <TimetablePage />}
        {active === 'attendance' && <AttendancePage />}
        {active === 'my-attendance' && <MyAttendancePage />}
        {active === 'exams' && <ExamsPage />}
      </main>
    </div>
  );
}
