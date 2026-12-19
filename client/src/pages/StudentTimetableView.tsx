import React from 'react';
import { useAuth } from '../context/AuthContext';
import { CampusGate } from '../academic/CampusGate';
import { SectionTimetable } from '../academic/TimetableAcademic';
import { findStudent, getTimetables } from '../academic/sampleData';

// The student's own class timetable, read from the same published data as every other timetable.
const Mine: React.FC = () => {
  const { user } = useAuth();
  const sid = (user as { student_id?: string | number } | null)?.student_id;
  const st = sid != null ? findStudent(String(sid)) : null;
  if (!st || !getTimetables().get(st.sectionId)) {
    return <div className="rounded-3xl border border-[#ded9cf] bg-[#fdfcfb] p-10 text-center text-sm text-slate-500">Your timetable hasn't been published yet.</div>;
  }
  return <SectionTimetable sectionId={st.sectionId} />;
};

export const StudentTimetableView: React.FC = () => (
  <CampusGate><Mine /></CampusGate>
);
