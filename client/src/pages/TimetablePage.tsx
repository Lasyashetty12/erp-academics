import { useEffect, useMemo, useState } from 'react';
import { useAuth } from '../context/AuthContext';
import { api, fetchAll } from '../services/api';
import { Button, Card, ErrorText, Field, inputClass } from '../components/ui';

interface SchoolClass {
  id: number;
  name: string;
  code: string;
}

interface Entry {
  id: number;
  school_class: number;
  subject_name: string;
  teacher_name: string;
  room_name: string;
  day_of_week: string;
  period_number: number;
}

const DAYS = ['Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday'];

export function TimetablePage() {
  const { user } = useAuth();
  const isAdmin = user?.role === 'ADMIN' || user?.role === 'PRINCIPAL';
  const [classes, setClasses] = useState<SchoolClass[]>([]);
  const [classId, setClassId] = useState<string>('');
  const [entries, setEntries] = useState<Entry[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  useEffect(() => {
    if (isAdmin)
      fetchAll<SchoolClass>('/api/academics/classes')
        .then(setClasses)
        .catch(() => setError('Could not load classes.'));
  }, [isAdmin]);

  async function load() {
    setError(null);
    try {
      const query = isAdmin && classId ? `?school_class=${classId}` : '';
      setEntries(await fetchAll<Entry>(`/api/timetable/${query}`));
    } catch {
      setError('Could not load the timetable.');
    }
  }

  useEffect(() => {
    if (!isAdmin || classId) void load();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [classId, isAdmin]);

  async function regenerate() {
    setError(null);
    setNotice(null);
    try {
      const body = classId ? { school_class: Number(classId) } : {};
      const job = await api<{ task_id: string }>('/api/timetable/generate', { method: 'POST', body });
      setNotice(`Timetable is being built (job ${job.task_id.slice(0, 8)}). Refresh in a moment.`);
      setTimeout(load, 1500);
    } catch {
      setError('Could not start the timetable build.');
    }
  }

  const periods = useMemo(() => [...new Set(entries.map((e) => e.period_number))].sort((a, b) => a - b), [entries]);
  const cell = useMemo(() => {
    const map = new Map<string, Entry>();
    entries.forEach((e) => map.set(`${e.day_of_week}-${e.period_number}`, e));
    return map;
  }, [entries]);

  return (
    <Card
      title="Timetable"
      action={
        isAdmin ? (
          <div className="flex items-end gap-2">
            <Field label="Class">
              <select className={inputClass} value={classId} onChange={(e) => setClassId(e.target.value)}>
                <option value="">All classes</option>
                {classes.map((c) => (
                  <option key={c.id} value={c.id}>
                    {c.code} {c.name}
                  </option>
                ))}
              </select>
            </Field>
            <Button onClick={regenerate}>Build timetable</Button>
          </div>
        ) : null
      }
    >
      <ErrorText error={error} />
      {notice && <p className="mb-3 text-sm text-emerald-700">{notice}</p>}
      {entries.length === 0 ? (
        <p className="text-sm text-slate-500">No periods yet.</p>
      ) : (
        <div className="overflow-x-auto">
          <table className="min-w-full border-collapse text-sm">
            <thead>
              <tr>
                <th className="border bg-slate-100 px-2 py-1 text-left">Period</th>
                {DAYS.map((d) => (
                  <th key={d} className="border bg-slate-100 px-2 py-1 text-left">
                    {d}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {periods.map((p) => (
                <tr key={p}>
                  <td className="border px-2 py-1 font-medium">P{p}</td>
                  {DAYS.map((d) => {
                    const e = cell.get(`${d}-${p}`);
                    return (
                      <td key={d} className="border px-2 py-1 align-top">
                        {e ? (
                          <div>
                            <div className="font-medium">{e.subject_name}</div>
                            <div className="text-xs text-slate-500">
                              {e.teacher_name} · {e.room_name}
                            </div>
                          </div>
                        ) : (
                          <span className="text-slate-300">-</span>
                        )}
                      </td>
                    );
                  })}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </Card>
  );
}
