import { useEffect, useState, type FormEvent } from 'react';
import { useAuth } from '../context/AuthContext';
import { api, fetchAll } from '../services/api';
import { Button, Card, ErrorText, Field, inputClass } from '../components/ui';

interface Exam {
  id: number;
  name: string;
  exam_type: string;
  academic_year: string;
  start_date: string;
  end_date: string;
}

interface ExamSubject {
  id: number;
  subject: number;
  subject_name: string;
  subject_code: string;
  school_class: number;
  max_marks: string;
  passing_marks: string;
}

interface Seat {
  student_name: string;
  room_name: string;
  seat_number: number;
}

interface StudentRow {
  id: number;
  full_name: string;
  roll_number: number;
}

interface MarkRow {
  student: number;
  marks: string | null;
  is_absent: boolean;
}

export function ExamsPage() {
  const { user } = useAuth();
  const isStaff = user?.role === 'ADMIN' || user?.role === 'PRINCIPAL';
  const isTeacher = user?.role === 'TEACHER';
  const [exams, setExams] = useState<Exam[]>([]);
  const [selectedExam, setSelectedExam] = useState<Exam | null>(null);
  const [examSubjects, setExamSubjects] = useState<ExamSubject[]>([]);
  const [seats, setSeats] = useState<Seat[]>([]);
  const [markingSubject, setMarkingSubject] = useState<ExamSubject | null>(null);
  const [roster, setRoster] = useState<StudentRow[]>([]);
  const [marks, setMarks] = useState<Record<number, { value: string; absent: boolean }>>({});
  const [message, setMessage] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [newExam, setNewExam] = useState({
    name: '',
    exam_type: 'Unit Test',
    academic_year: '2026-27',
    start_date: '',
    end_date: ''
  });

  useEffect(() => {
    fetchAll<Exam>('/api/exams/')
      .then(setExams)
      .catch(() => setError('Could not load exams.'));
  }, []);

  useEffect(() => {
    setSeats([]);
    setMarkingSubject(null);
    if (!selectedExam) return setExamSubjects([]);
    fetchAll<ExamSubject>(`/api/exams/subjects?exam=${selectedExam.id}`)
      .then(setExamSubjects)
      .catch(() => setError('Could not load exam subjects.'));
  }, [selectedExam]);

  async function createExam(event: FormEvent) {
    event.preventDefault();
    setError(null);
    try {
      const created = await api<Exam>('/api/exams/', { method: 'POST', body: newExam });
      setExams([created, ...exams]);
      setNewExam({ ...newExam, name: '', start_date: '', end_date: '' });
      setMessage('Exam created. Add its subjects next.');
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Could not create the exam.');
    }
  }

  async function allocateSeats() {
    if (!selectedExam) return;
    setError(null);
    try {
      await api(`/api/exams/${selectedExam.id}/seating`, { method: 'POST' });
      setMessage('Seating is being allocated. Load the seats in a moment.');
      setTimeout(loadSeats, 1500);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Could not allocate seats.');
    }
  }

  async function loadSeats() {
    if (!selectedExam) return;
    setError(null);
    try {
      setSeats(await api<Seat[]>(`/api/exams/${selectedExam.id}/seating`));
    } catch {
      setError('Could not load seating.');
    }
  }

  async function openMarks(subject: ExamSubject) {
    setError(null);
    setMessage(null);
    try {
      const [students, existing] = await Promise.all([
        fetchAll<StudentRow>(`/api/academics/students?school_class=${subject.school_class}`),
        api<Array<MarkRow>>(`/api/exams/subjects/${subject.id}/marks`)
      ]);
      const byStudent = new Map(existing.map((m) => [m.student, m]));
      setRoster(students);
      setMarks(
        Object.fromEntries(
          students.map((s) => {
            const row = byStudent.get(s.id);
            return [s.id, { value: row?.marks ?? '', absent: row?.is_absent ?? false }];
          })
        )
      );
      setMarkingSubject(subject);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Could not load the roster.');
    }
  }

  async function saveMarks() {
    if (!markingSubject) return;
    setError(null);
    try {
      const payload = roster.map((s) => {
        const m = marks[s.id] ?? { value: '', absent: false };
        return { student: s.id, marks: m.absent || m.value === '' ? null : Number(m.value), is_absent: m.absent };
      });
      const result = await api<{ saved: number }>(`/api/exams/subjects/${markingSubject.id}/marks`, {
        method: 'PUT',
        body: { marks: payload }
      });
      setMessage(`Saved marks for ${result.saved} students.`);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Could not save marks.');
    }
  }

  return (
    <div className="space-y-6">
      {isStaff && (
        <Card title="New exam">
          <form onSubmit={createExam} className="grid gap-3 sm:grid-cols-2 lg:grid-cols-6">
            <Field label="Name">
              <input
                className={inputClass}
                required
                value={newExam.name}
                onChange={(e) => setNewExam({ ...newExam, name: e.target.value })}
              />
            </Field>
            <Field label="Type">
              <input
                className={inputClass}
                required
                value={newExam.exam_type}
                onChange={(e) => setNewExam({ ...newExam, exam_type: e.target.value })}
              />
            </Field>
            <Field label="Academic year">
              <input
                className={inputClass}
                required
                value={newExam.academic_year}
                onChange={(e) => setNewExam({ ...newExam, academic_year: e.target.value })}
              />
            </Field>
            <Field label="Start">
              <input
                type="date"
                className={inputClass}
                required
                value={newExam.start_date}
                onChange={(e) => setNewExam({ ...newExam, start_date: e.target.value })}
              />
            </Field>
            <Field label="End">
              <input
                type="date"
                className={inputClass}
                required
                value={newExam.end_date}
                onChange={(e) => setNewExam({ ...newExam, end_date: e.target.value })}
              />
            </Field>
            <div className="flex items-end">
              <Button type="submit">Create</Button>
            </div>
          </form>
        </Card>
      )}

      <Card title="Exams">
        <ErrorText error={error} />
        {message && <p className="mb-3 text-sm text-emerald-700">{message}</p>}
        <ul className="divide-y">
          {exams.map((exam) => (
            <li key={exam.id} className="flex items-center justify-between py-2">
              <div>
                <div className="font-medium">{exam.name}</div>
                <div className="text-xs text-slate-500">
                  {exam.exam_type} · {exam.start_date} to {exam.end_date}
                </div>
              </div>
              <Button
                variant={selectedExam?.id === exam.id ? 'primary' : 'secondary'}
                onClick={() => setSelectedExam(exam)}
              >
                Open
              </Button>
            </li>
          ))}
          {exams.length === 0 && <li className="py-2 text-sm text-slate-500">No exams yet.</li>}
        </ul>
      </Card>

      {selectedExam && (
        <Card
          title={selectedExam.name}
          action={
            isStaff ? (
              <div className="flex gap-2">
                <Button variant="secondary" onClick={allocateSeats}>
                  Allocate seats
                </Button>
                <Button variant="secondary" onClick={loadSeats}>
                  Show seats
                </Button>
              </div>
            ) : (
              <Button variant="secondary" onClick={loadSeats}>
                My seat
              </Button>
            )
          }
        >
          <ul className="divide-y">
            {examSubjects.map((s) => (
              <li key={s.id} className="flex items-center justify-between py-2">
                <span className="text-sm">
                  {s.subject_code} {s.subject_name} · max {s.max_marks}, pass {s.passing_marks}
                </span>
                {(isStaff || isTeacher) && (
                  <Button variant="secondary" onClick={() => openMarks(s)}>
                    Enter marks
                  </Button>
                )}
              </li>
            ))}
            {examSubjects.length === 0 && <li className="py-2 text-sm text-slate-500">No subjects added.</li>}
          </ul>

          {seats.length > 0 && (
            <table className="mt-4 min-w-full text-sm">
              <thead>
                <tr className="border-b text-left text-slate-500">
                  <th className="py-2">Student</th>
                  <th>Room</th>
                  <th>Seat</th>
                </tr>
              </thead>
              <tbody>
                {seats.map((s, i) => (
                  <tr key={i} className="border-b">
                    <td className="py-2">{s.student_name}</td>
                    <td>{s.room_name}</td>
                    <td>{s.seat_number}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </Card>
      )}

      {markingSubject && (
        <Card
          title={`Marks: ${markingSubject.subject_code} ${markingSubject.subject_name}`}
          action={<Button onClick={saveMarks}>Save marks</Button>}
        >
          <div className="divide-y">
            {roster.map((s) => {
              const m = marks[s.id] ?? { value: '', absent: false };
              return (
                <div key={s.id} className="flex items-center justify-between gap-3 py-2 text-sm">
                  <span>
                    <span className="mr-2 text-slate-500">{s.roll_number}.</span>
                    {s.full_name}
                  </span>
                  <div className="flex items-center gap-3">
                    <input
                      type="number"
                      min={0}
                      step="0.5"
                      className={`${inputClass} w-24`}
                      disabled={m.absent}
                      value={m.value}
                      onChange={(e) => setMarks({ ...marks, [s.id]: { ...m, value: e.target.value } })}
                    />
                    <label className="flex items-center gap-1">
                      <input
                        type="checkbox"
                        checked={m.absent}
                        onChange={(e) => setMarks({ ...marks, [s.id]: { value: '', absent: e.target.checked } })}
                      />
                      Absent
                    </label>
                  </div>
                </div>
              );
            })}
          </div>
        </Card>
      )}
    </div>
  );
}
