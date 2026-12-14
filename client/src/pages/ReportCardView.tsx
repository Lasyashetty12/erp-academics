import { useEffect, useState } from 'react';
import { apiFetch } from '../services/api';

type Branding = { collegeName: string; tagline: string; campusName: string; logo: string };

type Row = { date: string; name: string; subjects: Record<string, number | null>; total: number; max: number; per: number | null };
type Section = {
  key: string; title: string; subjects: string[]; subjectMax: Record<string, number>; rows: Row[];
  average: { subjects: Record<string, number | null>; total: number | null; per: number | null };
};
type Report = {
  student: { name: string; roll_no: string | number; section: string; combination: string; language: string; father: string };
  attendance: { months: { month: string; work: number; present: number; per: number | null }[]; work: number; present: number; per: number | null };
  sections: Section[];
};

const CSS = `
.rc { font-family: Arial, Helvetica, sans-serif; color: #111; background: #fff; max-width: 780px; margin: 0 auto; padding: 22px 26px; font-size: 11px; }
.rc * { box-sizing: border-box; }
.rc-head { display: flex; align-items: center; gap: 14px; padding-bottom: 8px; margin-bottom: 4px; border-bottom: 3px double #d62b1f; }
.rc-head .logo { width: 72px; height: 72px; object-fit: contain; flex-shrink: 0; }
.rc-head .text { flex: 1; text-align: center; }
.rc-head .college { font-size: 22px; font-weight: 800; letter-spacing: .3px; color: #d62b1f; }
.rc-head .title { font-size: 13px; font-weight: 700; margin-top: 6px; color: #d62b1f; }
.rc-details { display: grid; grid-template-columns: 1fr 1fr; gap: 4px 24px; margin: 12px 0 14px; font-size: 11px; }
.rc-details b { font-weight: 700; display: inline-block; min-width: 92px; }
.rc-sec { font-size: 13px; font-weight: 700; margin: 14px 0 5px; color: #d62b1f; }
.rc-table { width: 100%; border-collapse: collapse; font-size: 10.5px; }
.rc-table th, .rc-table td { border: 1px solid #bbb; padding: 4px 6px; text-align: center; vertical-align: middle; }
.rc-table th { font-weight: 700; background: #f5f5f6; color: #222; }
.rc-table td.l { text-align: left; }
.rc-table tr.avg td { font-weight: 700; background: #fdeceb; }
.rc-btn { margin-top: 16px; background: #b91c1c; color: #fff; border: 0; border-radius: 6px; padding: 8px 16px; font-size: 12px; font-weight: 700; cursor: pointer; }
.rc-note { color: #555; font-size: 11px; padding: 12px 0; }
@media print {
  .rc-noprint { display: none !important; }
  .rc { padding: 0; max-width: none; }
  @page { size: A4; margin: 12mm; }
}
`;

const fmt = (v: number | null | undefined) => (v === null || v === undefined ? 'NA' : v);
const pct = (v: number | null | undefined) => (v === null || v === undefined ? 'NA' : `${v}%`);
const dash = (v: string | number | null | undefined) => (v === null || v === undefined || v === '' ? '—' : v);

function ExamTable({ section }: { section: Section }) {
  return (
    <table className="rc-table">
      <thead>
        <tr>
          <th>SlNo</th>
          <th>Date</th>
          <th>Name</th>
          {section.subjects.map((s) => (
            <th key={s}>{s} ({section.subjectMax[s] ?? '—'})</th>
          ))}
          <th>Total</th>
          <th>PER %</th>
        </tr>
      </thead>
      <tbody>
        {section.rows.map((r, i) => (
          <tr key={`${r.name}-${r.date}`}>
            <td>{i + 1}</td>
            <td>{r.date}</td>
            <td className="l">{r.name}</td>
            {section.subjects.map((s) => (
              <td key={s}>{fmt(r.subjects[s])}</td>
            ))}
            <td>{r.total}</td>
            <td>{pct(r.per)}</td>
          </tr>
        ))}
        <tr className="avg">
          <td colSpan={3}>AVERAGE</td>
          {section.subjects.map((s) => (
            <td key={s}>{fmt(section.average.subjects[s])}</td>
          ))}
          <td>{fmt(section.average.total)}</td>
          <td>{pct(section.average.per)}</td>
        </tr>
      </tbody>
    </table>
  );
}

// Pass studentId for staff; leave it out in the student view to show the logged-in student's own report.
export function ReportCardView({ studentId }: { studentId?: string }) {
  const [report, setReport] = useState<Report | null>(null);
  const [failed, setFailed] = useState(false);
  const [branding, setBranding] = useState<Branding | null>(null);

  // College name and logo come from the same branding settings as the rest of the app.
  useEffect(() => {
    apiFetch<{ branding: Branding }>('/branding')
      .then((res) => setBranding(res.branding))
      .catch(() => setBranding(null));
  }, []);

  useEffect(() => {
    const url = studentId
      ? `/exams/reports/cumulative?student_id=${studentId}`
      : '/exams/reports/me';
    setFailed(false);
    apiFetch<Report>(url)
      .then(setReport)
      .catch(() => { setReport(null); setFailed(true); });
  }, [studentId]);

  if (failed) return <div className="rc-note">Report card could not be loaded.</div>;
  if (!report) return <div className="rc-note">Loading report card…</div>;

  const { student, attendance, sections } = report;

  return (
    <>
      <style>{CSS}</style>
      <div className="rc">
        <div className="rc-head">
          <img className="logo" src={branding?.logo || '/logo.png'} alt="" onError={(e) => { e.currentTarget.style.display = 'none'; }} />
          <div className="text">
            <div className="college">{(branding?.collegeName || 'Campus').toUpperCase()}</div>
            <div className="title">PROGRESS REPORT CARD 2026-2027</div>
          </div>
        </div>

        <div className="rc-details">
          <div><b>Name:</b> {dash(student.name)}</div>
          <div><b>Combination:</b> {dash(student.combination)}</div>
          <div><b>Roll No:</b> {dash(student.roll_no)}</div>
          <div><b>Language:</b> {dash(student.language)}</div>
          <div><b>Section:</b> {dash(student.section)}</div>
          <div><b>Father:</b> {dash(student.father)}</div>
        </div>

        <div className="rc-sec">Attendance Reports</div>
        <table className="rc-table">
          <thead>
            <tr>
              <th className="l" style={{ width: '18%' }}></th>
              {attendance.months.map((m) => <th key={m.month}>{m.month}</th>)}
              <th>Total</th>
            </tr>
          </thead>
          <tbody>
            <tr>
              <td className="l">Work Days</td>
              {attendance.months.map((m) => <td key={m.month}>{m.work}</td>)}
              <td>{attendance.work}</td>
            </tr>
            <tr>
              <td className="l">Present</td>
              {attendance.months.map((m) => <td key={m.month}>{m.present}</td>)}
              <td>{attendance.present}</td>
            </tr>
            <tr>
              <td className="l">Percentage</td>
              {attendance.months.map((m) => <td key={m.month}>{pct(m.per)}</td>)}
              <td>{pct(attendance.per)}</td>
            </tr>
          </tbody>
        </table>

        {sections.map((s) => (
          <div key={s.key}>
            <div className="rc-sec">{s.title}</div>
            <ExamTable section={s} />
          </div>
        ))}

        <button className="rc-btn rc-noprint" onClick={() => window.print()}>Download PDF / Print</button>
      </div>
    </>
  );
}
