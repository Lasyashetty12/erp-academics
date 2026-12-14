import React, { useMemo, useState } from 'react';
import { Printer } from 'lucide-react';
import { useBrand } from '../context/BrandContext';
import { Student, TestResult, SubjectName, examFamily, sectionById, sectionResults, studentTests, getStudents, ExamFamily } from './sampleData';

// Progress report card laid out like the printed college card: details, attendance,
// PU examination marks, NEET / JEE / CET objective tests, signatures and counselling.

const RED = '#e0301e';
const ADDRESS = 'Demo address, Demo City – 000000';
const CONTACT = 'Phone: +91 00000 00000, Email: demo@example.com';

const dmy = (iso: string) => { const [y, m, d] = iso.split('-'); return `${d}-${m}-${y}`; };
const strHash = (s: string) => { let h = 2166136261; for (let i = 0; i < s.length; i++) { h ^= s.charCodeAt(i); h = Math.imul(h, 16777619); } return Math.abs(h >>> 0); };
const scale = (marks: number, max: number, to: number) => (max > 0 ? Math.max(0, Math.round((Math.max(0, marks) / max) * to)) : 0);
const pctOf = (a: number, b: number) => (b > 0 ? Math.round((a / b) * 100) : 0);

const MONTHS = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];
const WORK_DAYS: Record<number, number> = { 5: 13, 6: 22, 7: 18, 8: 22, 9: 14, 10: 18 };

const sub = (t: TestResult, s: SubjectName) => t.subjects.find((x) => x.subject === s);

interface Row { sl: number; date: string; name: string; cells: (number | null)[]; ranks: (number | null)[]; total: number; rank: number; per: number }

const th = 'border border-slate-800 px-1.5 py-1 text-center font-semibold align-middle';
const td = 'border border-slate-800 px-1.5 py-1 text-center';

const Heading: React.FC<{ children: React.ReactNode }> = ({ children }) => <h3 className="font-semibold text-[15px] mt-5 mb-1.5" style={{ color: RED }}>{children}</h3>;

export const ProgressReportCard: React.FC<{ student: Student }> = ({ student }) => {
  const { brand, logoSm } = useBrand();
  const sec = sectionById(student.sectionId)!;
  const fam = examFamily(sec);
  const tests = studentTests(student);
  const peers = useMemo(() => getStudents(student.sectionId).filter((x) => x.active), [student.sectionId]);
  const results = useMemo(() => sectionResults(student.sectionId), [student.sectionId]);

  // PU examination marks: each subject out of 35.
  const puSubjects = sec.subjects;
  const ownGroup = sec.std === '11' ? '1st PU syllabus' : sec.std === '12' ? '2nd PU syllabus' : 'LT syllabus';
  const puRows = tests.filter((t) => t.group === ownGroup && t.kind !== 'Weekly').map((t, i) => {
    const cells = puSubjects.map((s) => { const r = sub(t, s); return r ? scale(r.marks, r.max, 35) : null; });
    const total = cells.reduce<number>((a, c) => a + (c ?? 0), 0);
    return { sl: i + 1, date: dmy(t.date), name: t.name.toUpperCase(), cells, total, per: pctOf(total, puSubjects.length * 35) };
  });
  const avg = (i: number) => (puRows.length ? Math.round(puRows.reduce((a, r) => a + (r.cells[i] ?? 0), 0) / puRows.length) : 0);
  const avgTotal = puRows.length ? Math.round(puRows.reduce((a, r) => a + r.total, 0) / puRows.length) : 0;

  // Objective tests (NEET / JEE / CET): per-subject marks and rank inside the section.
  const objective = (family: ExamFamily, subjects: { label: string; from: SubjectName; part?: 0 | 1 }[], outOf: number, label: string) => {
    const list = tests.filter((t) => t.group === family);
    if (!list.length) return null;
    const marksFor = (t: TestResult, s: { from: SubjectName; part?: 0 | 1 }, stId: string) => {
      const mine = results.get(stId)![tests.indexOf(t)];
      const r = sub(mine, s.from); if (!r) return 0;
      const base = scale(r.marks, r.max, outOf);
      if (s.part === undefined) return base;
      const split = 0.42 + (strHash(stId + t.id + s.from) % 17) / 100; // botany / zoology share of the biology paper
      return Math.min(outOf, Math.round(base * (s.part === 0 ? split : 1 - split) * 1.9));
    };
    const rows: Row[] = list.map((t, i) => {
      const cells = subjects.map((s) => marksFor(t, s, student.id));
      const total = cells.reduce((a, c) => a + c, 0);
      const ranks = subjects.map((s, k) => 1 + peers.filter((p) => marksFor(t, s, p.id) > cells[k]).length);
      const rank = 1 + peers.filter((p) => subjects.reduce((a, s) => a + marksFor(t, s, p.id), 0) > total).length;
      return { sl: i + 1, date: dmy(t.date), name: t.name.toUpperCase().replace('MOCK TEST', 'OBJECTIVE TEST').replace(family, family), cells, ranks, total, rank, per: pctOf(total, subjects.length * outOf) };
    });
    const mean = (f: (r: Row) => number) => Math.round(rows.reduce((a, r) => a + f(r), 0) / rows.length);
    return { family, label, subjects, outOf, rows, avgCells: subjects.map((_, k) => mean((r) => r.cells[k] ?? 0)), avgRanks: subjects.map((_, k) => mean((r) => r.ranks[k] ?? 0)), avgTotal: mean((r) => r.total), avgRank: mean((r) => r.rank), avgPer: mean((r) => r.per) };
  };
  const NEET = [{ label: 'Physics', from: 'Physics' as SubjectName }, { label: 'Chemistry', from: 'Chemistry' as SubjectName }, { label: 'Botany', from: 'Biology' as SubjectName, part: 0 as const }, { label: 'Zoology', from: 'Biology' as SubjectName, part: 1 as const }];
  const JEE = [{ label: 'Physics', from: 'Physics' as SubjectName }, { label: 'Chemistry', from: 'Chemistry' as SubjectName }, { label: 'Maths', from: 'Mathematics' as SubjectName }];
  const CET = [{ label: 'Physics', from: 'Physics' as SubjectName }, { label: 'Chemistry', from: 'Chemistry' as SubjectName }, { label: 'Maths', from: 'Mathematics' as SubjectName }, { label: 'Biology', from: 'Biology' as SubjectName }];
  const blocks = [
    fam !== 'JEE' && fam !== 'KCET' ? objective('NEET', NEET, 180, 'NEET Objective Tests') : null,
    fam === 'JEE' ? objective('JEE', JEE, 180, 'JEE Objective Tests') : null,
    objective('KCET', CET, 60, 'CET Objective Tests'),
  ].filter((b): b is NonNullable<typeof b> => !!b);

  // Attendance by month (sample figures until attendance is connected).
  const att = MONTHS.map((_, m) => {
    const days = WORK_DAYS[m]; if (!days) return null;
    const absent = strHash(student.id + m) % 4 === 0 ? 1 + (strHash(student.id + 'a' + m) % 3) : 0;
    const present = Math.max(0, days - absent - (m === 9 ? 0.5 : 0));
    return { days, present };
  });
  const tot = att.reduce((a, x) => ({ d: a.d + (x?.days ?? 0), p: a.p + (x?.present ?? 0) }), { d: 0, p: 0 });

  const note = `report-note-${student.id}`;
  const [counsel, setCounsel] = useState(() => { try { return localStorage.getItem(note) ?? ''; } catch { return ''; } });
  const [by, setBy] = useState('');
  const save = (v: string) => { setCounsel(v); try { localStorage.setItem(note, v); } catch { /* ignore */ } };
  const print = () => {
    document.body.classList.add('print-report');
    const done = () => { document.body.classList.remove('print-report'); window.removeEventListener('afterprint', done); };
    window.addEventListener('afterprint', done);
    window.print();
  };

  const details: [string, string][] = [
    ['Name:', student.name], ['Combination:', sec.stream],
    ['Roll No:', student.roll], ['Language:', student.no % 2 ? 'Hindi' : 'Kannada'],
    ['Section:', sec.title.replace(/^(\d+)(st|nd|th) - /, (_, n, s) => `${n}${s} - `)], ['10th:', student.sslc],
    ['Residence:', student.hostel ? 'Hosteller' : 'Day scholar'], ['Father:', student.fatherName],
  ];

  return (
    <div className="space-y-3">
      <div className="no-print flex items-center justify-between gap-3">
        <p className="text-xs text-slate-500">Marks come from this student's recorded tests. Attendance shows sample figures until attendance is connected.</p>
        <button onClick={print} className="inline-flex items-center gap-1.5 px-4 py-2 rounded-xl bg-[#a3161b] text-white text-xs font-bold shrink-0"><Printer className="w-4 h-4" /> Print / Save as PDF</button>
      </div>

      <div className="report-sheet bg-white border border-slate-200 rounded-xl p-6 sm:p-8 text-[12px] text-slate-900 max-w-[820px] mx-auto">
        <div className="flex items-center gap-4 pb-3 border-b-2" style={{ borderColor: RED }}>
          <img src={logoSm} alt="" className="w-16 h-16 object-contain" />
          <div className="flex-1 text-center">
            <div className="text-[26px] font-bold leading-tight" style={{ color: RED }}>{brand.collegeName.toUpperCase()}</div>
            <div className="text-[11px] text-slate-600">{ADDRESS}</div>
            <div className="text-[11px] text-slate-600">{CONTACT}</div>
          </div>
          <div className="w-16" />
        </div>
        <div className="text-center font-bold text-[14px] mt-3" style={{ color: RED }}>PROGRESS REPORT CARD 2026-2027</div>

        <dl className="grid grid-cols-[auto_1fr_auto_1fr] gap-x-4 gap-y-1.5 mt-4">
          {details.map(([k, v], i) => <React.Fragment key={i}><dt className="font-bold">{k}</dt><dd>{v}</dd></React.Fragment>)}
        </dl>

        <Heading>Attendance Reports</Heading>
        <table className="w-full border-collapse text-[11px]">
          <thead><tr><th className={`${th} text-left`}>Year 2026-27</th>{MONTHS.map((m) => <th key={m} className={th}>{m}</th>)}<th className={th}>Total</th></tr></thead>
          <tbody>
            <tr><td className={`${td} text-left`}>Work Days</td>{att.map((x, i) => <td key={i} className={td}>{x?.days ?? ''}</td>)}<td className={td}>{tot.d}</td></tr>
            <tr><td className={`${td} text-left`}>Present</td>{att.map((x, i) => <td key={i} className={td}>{x?.present ?? ''}</td>)}<td className={td}>{tot.p}</td></tr>
            <tr><td className={`${td} text-left`}>Percentage</td>{att.map((x, i) => <td key={i} className={td}>{x ? `${pctOf(x.present, x.days)}%` : ''}</td>)}<td className={td}>{pctOf(tot.p, tot.d)}%</td></tr>
          </tbody>
        </table>

        <Heading>PU Examination Marks</Heading>
        <table className="w-full border-collapse text-[11px]">
          <thead><tr><th className={th}>SlNo</th><th className={th}>Date</th><th className={th}>Name</th>{puSubjects.map((s) => <th key={s} className={th}>{s}<br />(35)</th>)}<th className={th}>Total</th><th className={th}>PER %</th></tr></thead>
          <tbody>
            {puRows.map((r) => <tr key={r.sl}><td className={td}>{r.sl}</td><td className={td}>{r.date}</td><td className={td}>{r.name}</td>{r.cells.map((c, i) => <td key={i} className={td}>{c ?? 'NA'}</td>)}<td className={`${td} font-bold`}>{r.total}</td><td className={td}>{r.per}%</td></tr>)}
            <tr className="bg-slate-50 font-semibold"><td className={`${td} text-right`} colSpan={3}>AVERAGE:</td>{puSubjects.map((_, i) => <td key={i} className={td}>{avg(i)}</td>)}<td className={td}>{avgTotal}</td><td className={td}>{pctOf(avgTotal, puSubjects.length * 35)}%</td></tr>
          </tbody>
        </table>

        {blocks.map((b) => (
          <React.Fragment key={b.family}>
            <Heading>{b.label}</Heading>
            <table className="w-full border-collapse text-[10.5px]">
              <thead><tr><th className={th}>SlNo</th><th className={th}>Date</th><th className={th}>Test Name</th>
                {b.subjects.map((s) => <React.Fragment key={s.label}><th className={th}>{s.label}<br />({b.outOf})</th><th className={th}>Rank</th></React.Fragment>)}
                <th className={th}>Total<br />({b.outOf * b.subjects.length})</th><th className={th}>Rank</th><th className={th}>Per%</th></tr></thead>
              <tbody>
                {b.rows.map((r) => <tr key={r.sl}><td className={td}>{r.sl}</td><td className={td}>{r.date}</td><td className={`${td} text-left`}>{r.name}</td>
                  {r.cells.map((c, i) => <React.Fragment key={i}><td className={td}>{c}</td><td className={td}>{r.ranks[i]}</td></React.Fragment>)}
                  <td className={`${td} font-bold`}>{r.total}</td><td className={td}>{r.rank}</td><td className={td}>{r.per}%</td></tr>)}
                <tr className="bg-slate-50 font-semibold"><td className={`${td} text-right`} colSpan={3}>AVERAGE</td>
                  {b.avgCells.map((c, i) => <React.Fragment key={i}><td className={td}>{c}</td><td className={td} /></React.Fragment>)}
                  <td className={td}>{b.avgTotal}</td><td className={td}>{b.avgRank}</td><td className={td}>{b.avgPer}%</td></tr>
              </tbody>
            </table>
          </React.Fragment>
        ))}

        <table className="border-collapse text-[11px] mt-6 w-72">
          <thead><tr><th className={`${th} text-left`}>Subjects</th><th className={th}>Signature</th></tr></thead>
          <tbody>{['Physics', 'Chemistry', 'Mathematics', 'Biology/CS', 'English', 'Kan/Hin/San'].map((s) => <tr key={s}><td className={`${td} text-left`}>{s}</td><td className={`${td} h-7`} /></tr>)}</tbody>
        </table>

        <Heading>Counsellings</Heading>
        <textarea value={counsel} onChange={(e) => save(e.target.value)} rows={4} placeholder="Academic related – measures to improve overall academics. Target: NEET / CET / PUC." className="w-full text-[12px] leading-relaxed border border-slate-300 rounded-lg p-2 resize-y print:border-0 print:p-0" />
        <div className="flex flex-wrap gap-x-10 gap-y-1 mt-2 text-[12px]">
          <span><b>Date:</b> {new Date().toLocaleDateString('en-GB').replace(/\//g, '-')}</span>
          <label><b>Counselled By:</b> <input value={by} onChange={(e) => setBy(e.target.value)} placeholder="Name" className="border-b border-slate-300 outline-none px-1 w-44 print:border-0" /></label>
        </div>
      </div>
    </div>
  );
};
