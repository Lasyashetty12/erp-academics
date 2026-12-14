import React, { useEffect, useState } from 'react';
import { apiFetch } from '../services/api';
import { sectionById } from './sampleData';
import type { Student } from './sampleData';
import { ReportCardView } from '../pages/ReportCardView';

// "12th" -> "12", "LT" -> "LT", "PCMB" -> "PCMB": same rule on both sides of the match.
const norm = (v: string) => String(v).replace(/[^0-9A-Za-z]/g, '').replace(/(st|nd|rd|th)$/i, '').toUpperCase();

// Shows the database report for a sample student, matched by class (standard, stream, section) and roll number.
export const DbReportCard: React.FC<{ student: Student }> = ({ student }) => {
  const [profileId, setProfileId] = useState<number | null>(null);
  const [message, setMessage] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;
    setProfileId(null);
    setMessage(null);

    const load = async () => {
      const sec = sectionById(student.sectionId);
      if (!sec) {
        if (!cancelled) setMessage('This section is not mapped to the database.');
        return;
      }
      const classes = await apiFetch<{ results: any[] }>('/academics/classes');
      const want = [norm(sec.std), norm(sec.stream), norm(sec.code)].join('|');
      const match = classes.results.find(
        (c) => [norm(c.standard), norm(c.stream), norm(c.section)].join('|') === want,
      );
      if (!match) {
        if (!cancelled) setMessage(`No database class matches ${sec.title}.`);
        return;
      }
      const hit = await apiFetch<{ id: number }>(
        `/exams/reports/lookup?school_class=${match.id}&roll=${student.no}`,
      );
      if (!cancelled) setProfileId(hit.id);
    };

    load().catch(() => {
      if (!cancelled) setMessage('Could not find this student in the database.');
    });
    return () => {
      cancelled = true;
    };
  }, [student.id, student.sectionId, student.no]);

  if (message) return <div className="p-4 text-sm text-slate-600">{message}</div>;
  if (profileId === null) return <div className="p-4 text-sm text-slate-500">Loading report card…</div>;
  return <ReportCardView studentId={String(profileId)} />;
};
