import { useEffect, useState } from 'react';
import { api } from '../services/api';
import { Card, ErrorText } from '../components/ui';

interface Row {
  subject_code: string;
  subject_name: string;
  total: number;
  attended: number;
  percentage: number | null;
}

export function MyAttendancePage() {
  const [rows, setRows] = useState<Row[]>([]);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    api<Row[]>('/api/attendance/me/summary')
      .then(setRows)
      .catch(() => setError('Could not load your attendance.'));
  }, []);

  return (
    <Card title="My attendance">
      <ErrorText error={error} />
      {rows.length === 0 && !error ? (
        <p className="text-sm text-slate-500">No attendance recorded yet.</p>
      ) : (
        <table className="min-w-full text-sm">
          <thead>
            <tr className="border-b text-left text-slate-500">
              <th className="py-2">Subject</th>
              <th>Attended</th>
              <th>Total</th>
              <th>Percentage</th>
            </tr>
          </thead>
          <tbody>
            {rows.map((r) => (
              <tr key={r.subject_code} className="border-b">
                <td className="py-2">{r.subject_name}</td>
                <td>{r.attended}</td>
                <td>{r.total}</td>
                <td className={r.percentage !== null && r.percentage < 75 ? 'font-semibold text-red-600' : ''}>
                  {r.percentage === null ? '-' : `${r.percentage}%`}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </Card>
  );
}
