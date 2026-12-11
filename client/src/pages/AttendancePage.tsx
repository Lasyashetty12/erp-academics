import { useEffect, useState } from 'react';
import { api, fetchAll } from '../services/api';
import { Button, Card, ErrorText, Field, inputClass } from '../components/ui';

interface SchoolClass {
  id: number;
  name: string;
  code: string;
}

interface Subject {
  id: number;
  school_class: number;
  name: string;
  code: string;
}

interface Student {
  id: number;
  full_name: string;
  roll_number: number;
}

interface Session {
  id: number;
}

const STATUSES = ['PRESENT', 'ABSENT', 'LATE', 'EXCUSED', 'MEDICAL', 'ON_LEAVE'] as const;
type Status = (typeof STATUSES)[number];

export function AttendancePage() {
  const [classes, setClasses] = useState<SchoolClass[]>([]);
  const [subjects, setSubjects] = useState<Subject[]>([]);
  const [classId, setClassId] = useState('');
  const [subjectId, setSubjectId] = useState('');
  const [date, setDate] = useState(() => new Date().toISOString().slice(0, 10));
  const [period, setPeriod] = useState('1');
  const [session, setSession] = useState<Session | null>(null);
  const [students, setStudents] = useState<Student[]>([]);
  const [marks, setMarks] = useState<Record<number, Status>>({});
  const [message, setMessage] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    fetchAll<SchoolClass>('/api/academics/classes')
      .then(setClasses)
      .catch(() => setError('Could not load classes.'));
  }, []);

  useEffect(() => {
    setSubjectId('');
    if (!classId) return setSubjects([]);
    fetchAll<Subject>(`/api/academics/subjects?school_class=${classId}`)
      .then(setSubjects)
      .catch(() => setError('Could not load subjects.'));
  }, [classId]);

  async function openLecture() {
    setError(null);
    setMessage(null);
    try {
      const created = await api<Session>('/api/attendance/sessions', {
        method: 'POST',
        body: { school_class: Number(classId), subject: Number(subjectId), date, period_number: Number(period) }
      });
      const roster = await fetchAll<Student>(`/api/academics/students?school_class=${classId}`);
      setSession(created);
      setStudents(roster);
      setMarks(Object.fromEntries(roster.map((s) => [s.id, 'PRESENT' as Status])));
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Could not open the lecture.');
    }
  }

  async function save() {
    if (!session) return;
    setError(null);
    try {
      const payload = students.map((s) => ({ student: s.id, status: marks[s.id] ?? 'PRESENT' }));
      const result = await api<{ saved: number }>(`/api/attendance/sessions/${session.id}/marks`, {
        method: 'PUT',
        body: { marks: payload }
      });
      setMessage(`Saved attendance for ${result.saved} students.`);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Could not save attendance.');
    }
  }

  return (
    <div className="space-y-6">
      <Card title="Open a lecture">
        <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-5">
          <Field label="Class">
            <select className={inputClass} value={classId} onChange={(e) => setClassId(e.target.value)}>
              <option value="">Select class</option>
              {classes.map((c) => (
                <option key={c.id} value={c.id}>
                  {c.code} {c.name}
                </option>
              ))}
            </select>
          </Field>
          <Field label="Subject">
            <select
              className={inputClass}
              value={subjectId}
              onChange={(e) => setSubjectId(e.target.value)}
              disabled={!classId}
            >
              <option value="">Select subject</option>
              {subjects.map((s) => (
                <option key={s.id} value={s.id}>
                  {s.code} {s.name}
                </option>
              ))}
            </select>
          </Field>
          <Field label="Date">
            <input type="date" className={inputClass} value={date} onChange={(e) => setDate(e.target.value)} />
          </Field>
          <Field label="Period">
            <input
              type="number"
              min={1}
              className={inputClass}
              value={period}
              onChange={(e) => setPeriod(e.target.value)}
            />
          </Field>
          <div className="flex items-end">
            <Button onClick={openLecture} disabled={!classId || !subjectId}>
              Open lecture
            </Button>
          </div>
        </div>
        <ErrorText error={error} />
      </Card>

      {session && (
        <Card
          title={`Mark attendance (${students.length} students)`}
          action={<Button onClick={save}>Save attendance</Button>}
        >
          <div className="divide-y">
            {students.map((s) => (
              <div key={s.id} className="flex items-center justify-between gap-3 py-2">
                <span className="text-sm">
                  <span className="mr-2 text-slate-500">{s.roll_number}.</span>
                  {s.full_name}
                </span>
                <select
                  className={inputClass}
                  value={marks[s.id] ?? 'PRESENT'}
                  onChange={(e) => setMarks({ ...marks, [s.id]: e.target.value as Status })}
                >
                  {STATUSES.map((st) => (
                    <option key={st} value={st}>
                      {st.replace('_', ' ').toLowerCase()}
                    </option>
                  ))}
                </select>
              </div>
            ))}
          </div>
          {message && <p className="mt-3 text-sm text-emerald-700">{message}</p>}
        </Card>
      )}
    </div>
  );
}
