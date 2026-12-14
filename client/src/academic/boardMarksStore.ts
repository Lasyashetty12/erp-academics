// Board exam marks, kept on this device (like the rest of the academic screens) until the database is connected.
export interface BoardExamMarks {
  id: string; examName: string; academicYear: string; date: string; subject: string;
  max: number; passing: number; sectionId: string; marks: Record<string, number | null>; savedAt: string;
}
const KEY = 'mt-board-marks';
export const markId = (sectionId: string, examName: string, subject: string) => `${sectionId}|${examName.trim().toLowerCase()}|${subject}`;
export const loadBoardMarks = (): BoardExamMarks[] => { try { const v = localStorage.getItem(KEY); return v ? (JSON.parse(v) as BoardExamMarks[]) : []; } catch { return []; } };
export const saveBoardMark = (rec: BoardExamMarks) => {
  const list = loadBoardMarks().filter((x) => x.id !== rec.id);
  list.push(rec);
  try { localStorage.setItem(KEY, JSON.stringify(list)); } catch { /* storage blocked */ }
};
