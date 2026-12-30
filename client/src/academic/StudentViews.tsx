import React, { useMemo, useState } from 'react';
import { createPortal } from 'react-dom';
import { apiFetch } from '../services/api';
import { TestAnalysis as OnlineTestAnalysis } from '../features/online-tests/TestAnalysis';
import { RichText } from '../features/online-tests/RichText';
import { DbReportCard } from './DbReportCard';
import { ArrowLeft, Award, ClipboardCheck, Crosshair, Download, FileText, Pencil, Phone, XCircle } from 'lucide-react';
import {
  Student, SubjectName, TestResult, isReal, realStanding, type ApiAnalysisTest, examFamily, QResult, chapterReport, chapterRanks, chapterTests, leaderboard, ordinal, pct, sectionById, sectionResults, studentTests, getStudents, staffById,
} from './sampleData';
import { Avatar, ChapterIcon, SubjectIcon, EditableCard, PhotoBox, Bar, BarChart, Card, Chip, Donut, GREEN, GREY, AMBER, RED, Legend, LineChart, Pill, StatCard, Stacked, TabBar } from './ui';

// ---------- student grid (photo + roll number) ----------
export const StudentGrid: React.FC<{ sectionId: string; onOpen: (id: string) => void }> = ({ sectionId, onOpen }) => {
  const [tab, setTab] = useState<'All' | 'Deactivated Students'>('All');
  const [q, setQ] = useState('');
  const all = getStudents(sectionId);
  const list = all.filter((s) => (tab === 'All' ? s.active : !s.active)).filter((s) => !q || s.name.toLowerCase().includes(q.toLowerCase()) || s.roll.includes(q));
  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex gap-2">
          <Chip active={tab === 'All'} onClick={() => setTab('All')}>All ({all.length - all.filter((s) => !s.active).length})</Chip>
          <Chip active={tab !== 'All'} onClick={() => setTab('Deactivated Students')}>Deactivated Students ({all.filter((s) => !s.active).length})</Chip>
        </div>
        <input value={q} onChange={(e) => setQ(e.target.value)} placeholder="Search name or roll number" className="w-full sm:w-64 px-3.5 py-2 text-sm rounded-xl border border-[#ded9cf] bg-white outline-none focus:border-[#c7222a]" />
      </div>
      {list.length === 0 ? (
        <Card><p className="text-center text-sm text-slate-500 py-8">No students match.</p></Card>
      ) : tab !== 'All' ? (
        <div className="space-y-3">
          {list.map((s) => (
            <button key={s.id} onClick={() => onOpen(s.id)} className="mt-tile-card w-full text-left rounded-2xl border border-[#ece4da] bg-white p-3.5 flex items-start gap-3 hover:border-[#d9a85a] transition">
              <Avatar name={s.name} pid={s.id} size={46} />
              <span className="min-w-0 flex-1">
                <span className="block text-sm font-semibold text-slate-900">{s.no}. {s.name}</span>
                <span className="block text-xs text-slate-500">Roll Number: {s.roll}</span>
                <span className="block text-xs text-slate-600 mt-1"><span className="inline-flex items-center gap-1 text-[#a3161b]"><Pencil className="w-3 h-3" /></span> Reason: {s.deact?.reason}</span>
                <span className="mt-1 flex flex-wrap gap-x-5 gap-y-0.5 text-[11px] text-slate-500">
                  <span><b className="text-slate-600">Deactivated Staff:</b> {s.deact?.staff}</span>
                  <span><b className="text-slate-600">Date:</b> {s.deact?.date}</span>
                </span>
              </span>
            </button>
          ))}
        </div>
      ) : (
        <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
          {list.map((s) => (
            <button key={s.id} onClick={() => onOpen(s.id)} className="mt-tile-card text-left rounded-2xl border border-[#ece4da] bg-white p-3 flex items-center gap-3 hover:border-[#d9a85a] transition">
              <span className="w-7 text-xs font-semibold text-slate-500 text-right shrink-0">{s.no}.</span>
              <Avatar name={s.name} pid={s.id} size={52} square />
              <span className="min-w-0">
                <span className="block text-sm font-semibold text-slate-900 truncate">{s.name}</span>
                <span className="block text-xs text-slate-500">Roll Number: {s.roll}</span>
              </span>
            </button>
          ))}
        </div>
      )}
    </div>
  );
};

const BackButton: React.FC<{ onClick: () => void }> = ({ onClick }) => (
  <button data-back onClick={onClick} className="inline-flex items-center gap-2 px-4 py-2 rounded-xl bg-[#a3161b] hover:bg-[#8f1218] text-white text-sm font-bold shadow-md shadow-[#a3161b]/25 ring-2 ring-[#a3161b]/20 transition focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[#a3161b]">
    <ArrowLeft className="w-4 h-4" /> Back
  </button>
);

const groupLabel = (g: string, sec: { batch?: string } & Parameters<typeof examFamily>[0]) => g === 'All tests' || g === 'Class tests' ? g : /1st PU/.test(g) ? '1st PU' : /2nd PU/.test(g) ? '2nd PU' : `${g} mock tests${g === examFamily(sec) ? ' (your batch)' : ''}`;
const useGroups = (student: Student) => {
  const allTests = studentTests(student);
  return useMemo(() => {
    const own = examFamily(sectionById(student.sectionId)!);
    const rank = (g: string) => (/syllabus/.test(g) ? 0 : g === own ? 1 : 2);
    return [...new Set(allTests.map((t) => t.group))].sort((a, b) => rank(a) - rank(b));
  }, [allTests, student.sectionId]);
};
const GroupChips: React.FC<{ student: Student; group: string; setGroup: (g: string) => void }> = ({ student, group, setGroup }) => {
  const groups = useGroups(student);
  const sec = sectionById(student.sectionId)!;
  if (groups.length < 2) return null;
  return (
    <div className="flex flex-wrap items-center gap-2">
      <span className="text-[11px] font-bold text-slate-500 mr-1">Tests</span>
      {['All tests', ...groups].map((g) => <Chip key={g} active={group === g} onClick={() => setGroup(g)}>{groupLabel(g, sec)}</Chip>)}
    </div>
  );
};

// ---------- profile ----------
type AView = { kind: 'overview' } | { kind: 'subject'; subject: SubjectName } | { kind: 'test'; testId: string; subject?: SubjectName } | { kind: 'chapter'; subject: SubjectName; chapter: string };

const TestAnalysisTab: React.FC<{ student: Student; view: AView; setView: (v: AView) => void; hist: AView[]; setHist: (h: AView[]) => void; group: string; setGroup: (g: string) => void }> = ({ student, view, setView, hist, setHist, group, setGroup }) => {
  const go = (n: AView) => { setHist([...hist, view]); setView(n); };
  const back = () => { const h = [...hist]; const p = h.pop() || { kind: 'overview' as const }; setHist(h); setView(p); };
  return (
    <>
      {view.kind === 'overview' ? <Overview student={student} group={group} setGroup={setGroup} onSubject={(s) => go({ kind: 'subject', subject: s })} onTest={(t) => go({ kind: 'test', testId: t })} onChapter={(s, c) => go({ kind: 'chapter', subject: s, chapter: c })} />
        : view.kind === 'subject' ? <SubjectAnalysis student={student} group={group} setGroup={setGroup} subject={view.subject} onBack={back} onTest={(t) => go({ kind: 'test', testId: t })} onChapter={(c) => go({ kind: 'chapter', subject: view.subject, chapter: c })} />
        : view.kind === 'chapter' ? <ChapterAnalysis student={student} group={group} setGroup={setGroup} subject={view.subject} chapter={view.chapter} onBack={back} onTest={(t) => go({ kind: 'test', testId: t, subject: view.subject })} />
        : <TestAnalysis student={student} testId={view.testId} subject={view.subject} onBack={back} />}
    </>
  );
};

/** The analysis on its own (state included), for a profile that has its own header and tabs. */
export const StudentTestAnalysis: React.FC<{ student: Student }> = ({ student }) => {
  const [view, setView] = useState<AView>({ kind: 'overview' });
  const [hist, setHist] = useState<AView[]>([]);
  const [group, setGroup] = useState('All tests');
  return <TestAnalysisTab student={student} view={view} setView={setView} hist={hist} setHist={setHist} group={group} setGroup={setGroup} />;
};

export const StudentProfile: React.FC<{ student: Student }> = ({ student }) => {
  const sec = sectionById(student.sectionId)!;
  const [tab, setTab] = useState('Test Analysis');
  const [view, setView] = useState<AView>({ kind: 'overview' });
  const [hist, setHist] = useState<AView[]>([]);
  const [group, setGroup] = useState('All tests');
  const warden = student.warden;
  return (
    <div className="space-y-5">
      {/* header card */}
      <div className="rounded-3xl bg-[#8f1218] text-white p-5 sm:p-6 flex flex-col sm:flex-row gap-5">
        <PhotoBox pid={student.id} name={student.name} size={96} />
        <div className="min-w-0 flex-1">
          <h2 className="text-xl font-bold font-heading">{student.name}</h2>
          <dl className="mt-2 grid grid-cols-1 sm:grid-cols-2 gap-x-8 gap-y-1 text-[13px] text-white/85">
            <div><dt className="inline text-white/60">Section: </dt><dd className="inline font-medium">{sec.title}</dd></div>
            <div><dt className="inline text-white/60">Roll No: </dt><dd className="inline font-medium">{student.roll}</dd></div>
            <div><dt className="inline text-white/60">SSLC: </dt><dd className="inline font-medium">{student.sslc}</dd></div>
            <div><dt className="inline text-white/60">Father Occupation: </dt><dd className="inline font-medium">{student.fatherOccupation}</dd></div>
            <div className="sm:col-span-2">
              <dt className="inline text-white/60">Hostel: </dt>
              <dd className="inline font-medium">{student.hostel ? `${student.hostel.block} (${student.hostel.floor} → ${student.hostel.room} → ${student.hostel.bed})` : 'Day Scholar'}</dd>
            </div>
            {warden && (
              <div className="sm:col-span-2">
                <dt className="inline text-white/60">Hostel Warden: </dt>
                <dd className="inline font-medium">{warden.name} - {warden.phone}</dd>
              </div>
            )}
          </dl>
        </div>
      </div>

      <TabBar items={['Test Analysis', 'Report Card', 'Documents', 'Personal Details']} value={tab} onChange={(t) => { setTab(t); setView({ kind: 'overview' }); setHist([]); }} />

      {tab === 'Test Analysis' && <TestAnalysisTab student={student} view={view} setView={setView} hist={hist} setHist={setHist} group={group} setGroup={setGroup} />}
      {tab === 'Report Card' && <DbReportCard student={student} />}
      {tab === 'Documents' && <Documents student={student} />}
      {tab === 'Personal Details' && (
        <EditableCard id={student.id} title="Personal details" fields={([['name', 'Full name', student.name], ['gender', 'Gender', student.gender], ['dob', 'Date of birth', student.dob], ['blood', 'Blood group', student.blood], ['father', "Father's name", student.fatherName], ['occ', 'Father occupation', student.fatherOccupation], ['phone', 'Parent mobile', student.phone], ['sslc', 'SSLC board', student.sslc], ['ct', 'Class teacher', staffById(sec.classTeacherId)?.name || '-'], ['batch', 'Batch', sec.batch]] as [string, string, string][]).map(([key, label, value]) => ({ key, label, value, locked: key === 'ct' || key === 'batch' }))} />
      )}
    </div>
  );
};

// ---------- documents ----------
const Documents: React.FC<{ student: Student }> = ({ student }) => (
  <Card title="Documents" right={<Pill tone="gold">{student.docs.filter((d) => d.status === 'Verified').length}/{student.docs.length} verified</Pill>}>
    <ul className="divide-y divide-[#f3ede6]">
      {student.docs.map((d) => (
        <li key={d.name} className="flex items-center gap-3 py-3">
          <span className="w-10 h-10 rounded-xl bg-[#fff1ee] text-[#a3161b] inline-flex items-center justify-center shrink-0"><FileText className="w-5 h-5" /></span>
          <div className="min-w-0 flex-1">
            <p className="text-sm font-semibold text-slate-900 truncate">{d.name}</p>
            <p className="text-[11px] text-slate-500">{d.status === 'Missing' ? 'Not uploaded yet' : `${d.size} · updated ${d.updated}`}</p>
          </div>
          <Pill tone={d.status === 'Verified' ? 'green' : d.status === 'Pending' ? 'amber' : 'red'}>{d.status}</Pill>
          <button disabled={d.status === 'Missing'} className="p-2 rounded-lg border border-[#ded9cf] text-slate-600 hover:text-[#a3161b] disabled:opacity-40" title="Download"><Download className="w-4 h-4" /></button>
        </li>
      ))}
    </ul>
    <p className="text-[11px] text-slate-500 mt-3">Sample documents. Uploaded files will be saved with the student record.</p>
  </Card>
);

// ---------- overview analysis ----------
const Overview: React.FC<{ student: Student; group: string; setGroup: (g: string) => void; onSubject: (s: SubjectName) => void; onTest: (id: string) => void; onChapter: (s: SubjectName, c: string) => void }> = ({ student, group, setGroup, onSubject, onTest, onChapter }) => {
  const sec = sectionById(student.sectionId)!;
  const allTests = studentTests(student);
  const groups = useGroups(student);
  const tests = useMemo(() => (group === 'All tests' ? allTests : allTests.filter((t) => t.group === group)), [allTests, group]);
  const board = leaderboard(student.sectionId);
  const me = board.find((b) => b.st.id === student.id)!;
  const standing = realStanding(student);
  const [filter, setFilter] = useState<'All' | SubjectName>('All');
  const groupSubjects = useMemo(() => [...new Set(tests.flatMap((t) => t.subjects.map((x) => x.subject)))], [tests]);
  const picked = filter !== 'All' && groupSubjects.includes(filter) ? filter : 'All';
  const subs = picked === 'All' ? groupSubjects : [picked];

  const totals = useMemo(() => {
    let c = 0, w = 0, s = 0, mins = 0, marks = 0, max = 0;
    tests.forEach((t) => t.subjects.filter((x) => subs.includes(x.subject)).forEach((x) => { c += x.correct; w += x.wrong; s += x.skipped; mins += x.mins; marks += x.marks; max += x.max; }));
    return { c, w, s, mins, percent: Math.max(0, pct(marks, max)) };
  }, [tests, filter]); // eslint-disable-line react-hooks/exhaustive-deps

  const last10 = tests.slice(-10);
  return (
    <div className="space-y-5">
      <GroupChips student={student} group={group} setGroup={setGroup} />
      <div className="flex flex-wrap gap-2">
        <Chip active={picked === 'All'} onClick={() => setFilter('All')}>All</Chip>
        {groupSubjects.map((s) => <Chip key={s} active={picked === s} onClick={() => setFilter(s)}><span className="inline-flex items-center gap-1.5"><SubjectIcon subject={s} className="w-5 h-5" />{s}</span></Chip>)}
      </div>
      <div className="grid grid-cols-2 lg:grid-cols-6 gap-3">
        <StatCard label="Class rank" value={standing ? standing.rank : me.rank} suffix={`of ${standing ? standing.size : board.length}`} />
        <StatCard label="Total tests" value={tests.length} tone="slate" />
        <StatCard label="Total absents" value={me.absents} tone="gold" />
        <StatCard label="Total percentage" value={totals.percent} suffix="% overall" tone="green" />
        <StatCard label="Questions attempted" value={totals.c + totals.w} suffix={`${totals.s} left blank`} tone="slate" />
        <StatCard label="Time spent" value={Math.round(totals.mins / 60)} suffix="hours on tests" tone="gold" />
      </div>

      <Card title="Subjects report" right={<Legend items={[{ label: 'Correct', color: GREEN }, { label: 'Wrong', color: RED }, { label: 'Unattempted', color: AMBER }]} />}>
        <div className="space-y-3">
          {subs.map((sub) => {
            let c = 0, w = 0, s = 0;
            tests.forEach((t) => t.subjects.filter((x) => x.subject === sub).forEach((x) => { c += x.correct; w += x.wrong; s += x.skipped; }));
            return (
              <button key={sub} onClick={() => onSubject(sub)} className="w-full text-left group">
                <div className="flex justify-between text-xs mb-1"><span className="inline-flex items-center gap-2 font-semibold text-slate-800 group-hover:text-[#a3161b]"><SubjectIcon subject={sub} className="w-7 h-7" />{sub}</span><span className="text-slate-500">{pct(c, c + w + s)}% correct · view analysis</span></div>
                <Stacked parts={[{ v: c, color: GREEN }, { v: w, color: RED }, { v: s, color: AMBER }]} />
              </button>
            );
          })}
        </div>
      </Card>

      <div className="grid lg:grid-cols-2 gap-5">
        <Card title="Last 10 tests" right={<span className="text-[11px] text-slate-500">tap a bar for test analysis</span>}>
          <BarChart max={100} data={last10.map((t) => ({
            label: t.name.replace(/(Unit|Weekly|Part|Grand) Test /, '$1 ').replace('Weekly', 'W').replace('Unit', 'U').replace('Part', 'P').replace('Grand', 'G').replace('1st PU Syllabus Test', 'PU1 S').replace(' Mock Test ', ' M'),
            title: `${t.name}: ${t.percent}%`, onClick: () => onTest(t.id),
            parts: [{ v: t.percent, color: t.percent >= 70 ? GREEN : t.percent >= 45 ? AMBER : RED }],
          }))} showValues />
          <div className="mt-3"><Legend items={[{ label: '70%+', color: GREEN }, { label: '45-69%', color: AMBER }, { label: 'Below 45%', color: RED }]} /></div>
        </Card>
        <Card title="Statistics">
          <Donut size={160} centre={`${totals.percent}%`} centreSub="score" parts={[
            { label: 'Correct', v: totals.c, color: GREEN }, { label: 'Wrong', v: totals.w, color: RED }, { label: 'Unattempted', v: totals.s, color: AMBER },
          ]} />
        </Card>
      </div>

      {(() => {
        // Only chapters the student actually answered in a real test: a chapter with nothing attempted has no result to show.
        const rows = subs.flatMap((sub) => chapterReport(student, sub, group).map((c) => ({ ...c, sub })))
          .filter((c) => isReal(student) && c.correct + c.wrong > 0).sort((a, b) => a.accuracy - b.accuracy).slice(0, 12);
        return (
          <Card title="Chapters report" right={<span className="text-[11px] text-slate-500">from the tests taken</span>}>
            {rows.length === 0 ? (
              <p className="text-sm text-slate-500 py-4">No chapter results yet. They appear here after the student answers questions in a test.</p>
            ) : (
              <div className="grid sm:grid-cols-2 gap-x-8 gap-y-3">
                {rows.map((c) => (
                  <button key={c.sub + c.chapter} onClick={() => onChapter(c.sub, c.chapter)} className="text-left group">
                    <div className="flex justify-between items-center text-xs mb-1"><span className="inline-flex items-center gap-2 text-slate-700 group-hover:text-[#a3161b]"><ChapterIcon chapter={c.chapter} className="w-5 h-5" />{c.chapter} <span className="text-slate-500">· {c.sub}</span></span><b className="text-slate-900">{c.accuracy}%</b></div>
                    <Bar value={c.accuracy} color={c.accuracy >= 70 ? GREEN : c.accuracy >= 45 ? AMBER : RED} />
                    <p className="text-[10px] text-slate-400 mt-0.5">{c.correct} right · {c.wrong} wrong · {c.skipped} left blank · {c.tests} test{c.tests === 1 ? '' : 's'}</p>
                  </button>
                ))}
              </div>
            )}
            {rows.length > 0 && <p className="text-[11px] text-slate-500 mt-3">Showing the weakest chapters first.</p>}
          </Card>
        );
      })()}

      <Card title="Tests report" right={<span className="text-[11px] text-slate-500">{tests.length} tests · tap a row for the full test report</span>}>
        <div className="overflow-x-auto">
          <table className="w-full text-xs">
            <thead><tr className="text-left text-slate-500 border-b border-[#f0ebe4]">
              <th className="py-2 pr-3">Test</th><th className="pr-3">Date</th>
              {subs.map((sb) => <th key={sb} className="pr-3">{sb === 'Mathematics' ? 'Maths' : sb === 'Computer Science' ? 'CS' : sb.slice(0, 4)}</th>)}
              <th className="pr-3">Marks</th><th className="pr-3">%</th><th className="pr-3">Rank</th><th className="pr-3">Correct</th><th className="pr-3">Wrong</th><th>Blank</th>
            </tr></thead>
            <tbody>
              {tests.map((t) => (
                <tr key={t.id} onClick={() => onTest(t.id)} className="border-b border-[#f7f2ec] hover:bg-[#fff6f4] cursor-pointer">
                  <td className="py-2 pr-3 font-semibold text-slate-800 whitespace-nowrap">{t.name}</td><td className="pr-3 text-slate-500 whitespace-nowrap">{t.date}</td>
                  {subs.map((sb) => { const r = t.subjects.find((x) => x.subject === sb); return <td key={sb} className="pr-3">{r ? `${r.marks}/${r.max}` : '-'}</td>; })}
                  <td className="pr-3 font-semibold whitespace-nowrap">{t.marks}/{t.max}</td>
                  <td className="pr-3"><Pill tone={t.percent >= 70 ? 'green' : t.percent >= 45 ? 'amber' : 'red'}>{t.percent}%</Pill></td>
                  <td className="pr-3">{t.rank}<span className="text-slate-400">/{t.classSize}</span></td>
                  <td className="pr-3 text-emerald-700">{t.correct}</td><td className="pr-3 text-red-600">{t.wrong}</td><td className="text-amber-600">{t.skipped}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Card>
    </div>
  );
};

// ---------- subject level ----------
const SubjectAnalysis: React.FC<{ student: Student; group: string; setGroup: (g: string) => void; subject: SubjectName; onBack: () => void; onTest: (id: string) => void; onChapter: (c: string) => void }> = ({ student, group, setGroup, subject, onBack, onTest, onChapter }) => {
  const tests = studentTests(student).filter((t) => group === 'All tests' || t.group === group);
  const rows = tests.flatMap((t) => { const s = t.subjects.find((x) => x.subject === subject); return s ? [{ t, s }] : []; });
  const chapters = chapterReport(student, subject, group);
  const ranks = useMemo(() => chapterRanks(student, subject), [student, subject]);
  const sum = rows.reduce((a, r) => ({ c: a.c + r.s.correct, w: a.w + r.s.wrong, k: a.k + r.s.skipped, m: a.m + r.s.marks, x: a.x + r.s.max, mins: a.mins + r.s.mins }), { c: 0, w: 0, k: 0, m: 0, x: 0, mins: 0 });
  const [drill, setDrill] = useState<{ chapter: string; mode: 'practice' | 'retest' } | null>(null);
  const strong = [...chapters].sort((a, b) => b.accuracy - a.accuracy).slice(0, 3);
  const weak = [...chapters].sort((a, b) => a.accuracy - b.accuracy).slice(0, 3);
  // subject rank within section
  const rank = useMemo(() => {
    const res = sectionResults(student.sectionId);
    const totals = getStudents(student.sectionId).map((st) => ({ id: st.id, m: res.get(st.id)!.reduce((a, t) => a + (t.subjects.find((x) => x.subject === subject)?.marks ?? 0), 0) })).sort((a, b) => b.m - a.m);
    return totals.findIndex((x) => x.id === student.id) + 1;
  }, [student, subject]);
  return (
    <div className="space-y-5">
      <BackButton onClick={onBack} />
      <GroupChips student={student} group={group} setGroup={setGroup} />
      <h3 className="text-base font-bold font-heading text-slate-900 inline-flex items-center gap-3"><SubjectIcon subject={subject} className="w-10 h-10" />{subject} analysis</h3>
      <div className="grid grid-cols-2 lg:grid-cols-5 gap-3">
        {!isReal(student) && <StatCard label="Subject rank" value={rank} suffix="in section" />}
        <StatCard label="Average score" value={Math.max(0, pct(sum.m, sum.x))} suffix="% across tests" tone="green" />
        <StatCard label="Correct" value={sum.c} tone="green" />
        <StatCard label="Wrong" value={sum.w} tone="slate" />
        <StatCard label="Time spent" value={Math.round(sum.mins / 60)} suffix="hours" tone="gold" />
      </div>
      <Card title={`${subject} score by test`}>
        <LineChart points={rows.map((r) => ({ label: r.t.name[0] + r.t.name.split(' ').pop(), v: Math.max(0, pct(r.s.marks, r.s.max)) }))} />
      </Card>
      <div className="grid lg:grid-cols-2 gap-5">
        <Card className="lg:col-span-2 !p-0 overflow-hidden">
          <h3 className="text-sm font-bold text-slate-900 font-heading px-4 sm:px-5 pt-4 pb-2">Chapters Report</h3>
          <ul className="divide-y divide-[#f3ede6]">
            {chapters.map((c, i) => (
              <li key={c.chapter}>
                <button onClick={() => onChapter(c.chapter)} className="w-full text-left flex items-start gap-3 px-4 sm:px-5 py-3.5 hover:bg-[#fff8f4] transition">
                  <ChapterIcon chapter={c.chapter} className="w-9 h-9 mt-0.5" />
                  <span className="min-w-0 flex-1">
                    <span className="flex justify-between gap-3 text-sm"><span className="font-semibold text-slate-800 truncate">{i + 1}. {c.chapter}</span><b className="text-emerald-600 shrink-0">{c.percent}%</b></span>
                    <span className="block mt-1.5"><Bar value={c.percent} color={c.percent >= 70 ? GREEN : c.percent >= 45 ? AMBER : RED} h="h-2" /></span>
                    <span className="mt-2 flex flex-wrap gap-x-6 gap-y-1 text-[11px] text-slate-500">
                      {ranks[c.chapter] != null && <span className="inline-flex items-center gap-1"><Award className="w-3.5 h-3.5 text-amber-500" /><b className="text-slate-700">{ranks[c.chapter]}</b> Chapter rank</span>}
                      <span className="inline-flex items-center gap-1"><ClipboardCheck className="w-3.5 h-3.5 text-blue-600" />{c.tests} tests</span>
                      {!isReal(student) && <span className="inline-flex items-center gap-1"><XCircle className="w-3.5 h-3.5 text-red-500" />{(c.chapter.length + student.no) % 7 === 0 ? 1 : 0} absents</span>}
                      <span className="inline-flex items-center gap-1"><Crosshair className="w-3.5 h-3.5 text-rose-500" />{c.accuracy}% accuracy</span>
                    </span>
                  </span>
                </button>
              </li>
            ))}
          </ul>
        </Card>
        <div className="space-y-5">
          <Card title="Strong chapters">{strong.map((c) => <p key={c.chapter} className="flex justify-between text-sm py-1"><span>{c.chapter}</span><Pill tone="green">{c.accuracy}%</Pill></p>)}</Card>
          <Card title="Needs practice">
            {weak.map((c) => (
              <div key={c.chapter} className="flex flex-wrap items-center justify-between gap-2 text-sm py-1.5">
                <span className="flex items-center gap-2">{c.chapter}<Pill tone="red">{c.accuracy}%</Pill></span>
                <span className="flex gap-2">
                  <button onClick={() => setDrill({ chapter: c.chapter, mode: 'practice' })} className="px-2.5 py-1 rounded-lg border border-[#a3161b] text-[#a3161b] text-[11px] font-semibold hover:bg-[#fff6f4]">Practice</button>
                  <button onClick={() => setDrill({ chapter: c.chapter, mode: 'retest' })} className="px-2.5 py-1 rounded-lg bg-[#a3161b] text-white text-[11px] font-semibold">Retest</button>
                </span>
              </div>
            ))}
            {drill && <ChapterDrill student={student} subject={subject} group={group} chapter={drill.chapter} mode={drill.mode} onClose={() => setDrill(null)} />}
          </Card>
        </div>
      </div>
      <Card title={`${subject} in each test`}>
        <div className="overflow-x-auto">
          <table className="w-full text-xs">
            <thead><tr className="text-left text-slate-500 border-b border-[#f0ebe4]"><th className="py-2 pr-3">Test</th><th className="pr-3">Date</th><th className="pr-3">Correct</th><th className="pr-3">Wrong</th><th className="pr-3">Blank</th><th>Marks</th></tr></thead>
            <tbody>
              {rows.map(({ t, s }) => (
                <tr key={t.id} onClick={() => onTest(t.id)} className="border-b border-[#f7f2ec] hover:bg-[#fff6f4] cursor-pointer">
                  <td className="py-2 pr-3 font-semibold text-slate-800">{t.name}</td><td className="pr-3 text-slate-500">{t.date}</td>
                  <td className="pr-3 text-emerald-700">{s.correct}</td><td className="pr-3 text-red-600">{s.wrong}</td><td className="pr-3 text-amber-600">{s.skipped}</td><td className="font-semibold">{s.marks}/{s.max}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Card>
    </div>
  );
};

// ---------- chapter level: every test this chapter appeared in, question by question ----------
const ChapterAnalysis: React.FC<{ student: Student; group: string; setGroup: (g: string) => void; subject: SubjectName; chapter: string; onBack: () => void; onTest: (id: string) => void }> = ({ student, group, setGroup, subject, chapter, onBack, onTest }) => {
  const rows = useMemo(() => chapterTests(student, subject, chapter, group), [student, subject, chapter, group]);
  const row = chapterReport(student, subject, group).find((c) => c.chapter === chapter)!;
  const rank = chapterRanks(student, subject)[chapter];
  const mins = Math.round(rows.reduce((a, r) => a + r.secs, 0) / 60);
  return (
    <div className="space-y-5">
      <BackButton onClick={onBack} />
      <GroupChips student={student} group={group} setGroup={setGroup} />
      <h3 className="text-base font-bold font-heading text-slate-900 inline-flex items-center gap-3"><ChapterIcon chapter={chapter} className="w-9 h-9" />{chapter}<span className="text-xs font-medium text-slate-500">· {subject}</span></h3>
      <div className="grid grid-cols-2 lg:grid-cols-5 gap-3">
        <StatCard label="Chapter score" value={row.percent} suffix="%" tone="green" />
        {rank != null && <StatCard label="Chapter rank" value={rank} suffix="in section" />}
        <StatCard label="Tests attended" value={rows.length} tone="slate" />
        <StatCard label="Accuracy" value={row.accuracy} suffix="% of attempted" tone="gold" />
        <StatCard label="Time on chapter" value={mins} suffix="minutes" tone="slate" />
      </div>
      {rows.length === 0 && <Card><p className="text-sm text-slate-500">This chapter did not appear in the selected tests. Choose another test group above.</p></Card>}
      {rows.map(({ test, questions, correct, wrong, skipped, marks, max, secs }) => (
        <Card key={test.id} title={`${test.name} · ${test.date}`} right={<button onClick={() => onTest(test.id)} className="px-3 py-1.5 rounded-xl bg-[#a3161b] text-white text-xs font-semibold">View full test report</button>}>
          <div className="flex flex-wrap gap-x-6 gap-y-1 text-xs text-slate-600 mb-3">
            <span>Chapter marks <b className="text-slate-900">{marks}/{max}</b></span>
            <span className="text-emerald-700">{correct} correct</span><span className="text-red-600">{wrong} wrong</span><span className="text-amber-600">{skipped} blank</span>
            <span>Time on chapter <b className="text-slate-900">{Math.round(secs / 60)} min {secs % 60} sec</b></span>
            <span>Whole test: <b className="text-slate-900">{test.marks}/{test.max}</b> · {test.mins} min · rank {test.rank}</span>
          </div>
          <div className="overflow-x-auto">
            <table className="w-full text-xs">
              <thead><tr className="text-left text-slate-500 border-b border-[#f0ebe4]"><th className="py-2 pr-3">Q.No</th><th className="pr-3">Result</th><th className="pr-3">Your answer</th><th className="pr-3">Correct answer</th><th className="pr-3 w-44">Time taken</th></tr></thead>
              <tbody>
                {questions.map((q) => (
                  <tr key={q.n} className="border-b border-[#f7f2ec]">
                    <td className="py-2 pr-3 font-semibold text-slate-800">{q.n}</td>
                    <td className="pr-3"><Pill tone={q.status === 'correct' ? 'green' : q.status === 'wrong' ? 'red' : 'amber'}>{q.status === 'correct' ? 'Correct' : q.status === 'wrong' ? 'Wrong' : 'Not attempted'}</Pill></td>
                    <td className="pr-3">{q.marked}</td><td className="pr-3 font-semibold text-emerald-700">{q.key}</td>
                    <td className="pr-3"><div className="flex items-center gap-2"><div className="flex-1"><Bar value={Math.min(100, (q.secs / 150) * 100)} color={q.secs > 100 ? RED : q.secs > 60 ? AMBER : GREEN} h="h-1.5" /></div><span className="w-12 text-right text-slate-600">{q.secs}s</span></div></td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </Card>
      ))}
    </div>
  );
};


// ---------- question paper content (sample): one question, four options, key and a worked solution ----------
const optionsFor = (q: { n: number; chapter: string; key: string }) => {
  const base = (q.n * 7 + q.chapter.length * 3) % 9 + 2;
  return 'ABCD'.split('').map((l, i) => ({ l, text: `${base * (i + 1) + (i === 2 ? 1 : 0)} ${['units', 'units', 'units', 'units'][i]}` }));
};
const paperQ = (q: QResult) => {
  if (q.text) {
    const o = q.opts || [];
    return { text: q.text, opts: o, solution: q.solution || `The correct answer is option ${q.key}${o.find((x) => x.l === q.key) ? ` (${o.find((x) => x.l === q.key)?.text})` : ''}.` };
  }
  const opts = optionsFor(q);
  return {
    text: `A problem on ${q.chapter} (${q.subject}): find the required quantity using the standard result and the data given in the question.`,
    opts,
    solution: `Step 1: Identify the concept from ${q.chapter}. Step 2: Write the relevant formula and substitute the data. Step 3: Simplify to get option ${q.key} (${opts.find((o) => o.l === q.key)?.text}). Options that miss a factor or use the wrong sign are the common traps here.`,
  };
};
const QCard: React.FC<{ q: QResult; show: { opts?: boolean; key?: boolean; yours?: boolean; solution?: boolean }}> = ({ q, show }) => {
  const p = paperQ(q);
  const tone = q.status === 'correct' ? 'green' : q.status === 'wrong' ? 'red' : 'amber';
  return (
    <div className="rounded-2xl border border-[#ece4da] bg-white p-4">
      <div className="flex items-start justify-between gap-3">
        <RichText className="text-sm text-slate-800" text={`**Q${q.n}.** ${p.text}`} images={q.images} />
        {show.yours && <Pill tone={tone}>{q.status === 'correct' ? 'Correct' : q.status === 'wrong' ? 'Incorrect' : 'Skipped'}</Pill>}
      </div>
      <p className="text-[11px] text-slate-500 mt-1">{q.subject} · {q.chapter}{q.concept ? ` · ${q.concept}` : ''}</p>
      {show.opts && (
        <div className="grid sm:grid-cols-2 gap-2 mt-3">
          {p.opts.map((o) => {
            const isKey = show.key && o.l === q.key; const isMine = show.yours && o.l === q.marked && q.status === 'wrong';
            return <div key={o.l} className={`rounded-xl border px-3 py-2 text-xs ${isKey ? 'border-emerald-400 bg-emerald-50 text-emerald-800 font-semibold' : isMine ? 'border-red-300 bg-red-50 text-red-700' : 'border-[#ece4da] text-slate-700'}`}><span className="flex gap-1">({o.l}) <RichText text={o.text} images={q.optionImages?.[o.l.charCodeAt(0) - 65] || []} /></span>{isKey ? '  ✓' : isMine ? '  ✗ your answer' : ''}</div>;
          })}
        </div>
      )}
      {(show.yours || show.key) && !show.opts && (
        <p className="text-xs text-slate-600 mt-2">{show.yours && <>Your answer <b className={q.status === 'correct' ? 'text-emerald-700' : q.status === 'wrong' ? 'text-red-600' : 'text-amber-600'}>{q.marked === '-' ? 'not attempted' : q.marked}</b> · </>}{show.key && <>Correct answer <b className="text-emerald-700">{q.key}</b></>}</p>
      )}
      {show.solution && <div className="mt-3 rounded-xl bg-[#fff8f4] border border-[#f0dcd0] p-3 text-xs text-slate-700"><b>Solution.</b> <RichText text={p.solution} images={q.solutionImages} /></div>}
    </div>
  );
};

// ---------- one subject of a test (opened from a chapter) ----------
const SubjectOfTest: React.FC<{ test: TestResult; sres: TestResult['subjects'][number]; questions: QResult[] }> = ({ test, sres, questions }) => {
  const [pick, setPick] = useState<number | null>(null);
  const q = pick != null ? questions[pick] : null;
  const chapters = useMemo(() => {
    const m = new Map<string, { c: number; t: number }>();
    questions.forEach((x) => { const v = m.get(x.chapter) || { c: 0, t: 0 }; v.t++; if (x.status === 'correct') v.c++; m.set(x.chapter, v); });
    return Array.from(m.entries()).map(([chapter, v]) => ({ chapter, ...v })).sort((a, b) => a.c / a.t - b.c / b.t);
  }, [questions]);
  return (
    <div className="space-y-5">
      <div className="grid grid-cols-2 lg:grid-cols-5 gap-3">
        <StatCard label={`${sres.subject} marks`} value={sres.marks} suffix={`of ${sres.max}`} />
        <StatCard label="Correct" value={sres.correct} tone="green" />
        <StatCard label="Wrong" value={sres.wrong} tone="slate" />
        <StatCard label="Blank" value={sres.skipped} tone="gold" />
        <StatCard label="Accuracy" value={pct(sres.correct, sres.correct + sres.wrong)} suffix="% of attempted" tone="gold" />
      </div>
      <Card title={`${sres.subject} question palette`}>
        <div className="flex flex-wrap gap-1.5">
          {questions.map((x, i) => <button key={x.n} onClick={() => setPick(i)} className={`w-8 h-8 rounded-lg text-[11px] font-bold text-white ${x.status === 'correct' ? 'bg-emerald-500' : x.status === 'wrong' ? 'bg-red-500' : 'bg-slate-300'} ${pick === i ? 'ring-2 ring-offset-2 ring-[#a3161b]' : ''}`}>{i + 1}</button>)}
        </div>
        <div className="mt-3"><Legend items={[{ label: 'Correct', color: GREEN }, { label: 'Wrong', color: RED }, { label: 'Unattempted', color: GREY }]} /></div>
        {q && (
          <div className="mt-4 rounded-2xl bg-[#fff8f4] border border-[#f0dcd0] p-4 text-sm grid sm:grid-cols-4 gap-3">
            <div><p className="text-[11px] text-slate-500">Question {pick! + 1}</p><p className="font-semibold">{q.subject}</p><p className="text-xs text-slate-500">{q.chapter}</p></div>
            <div><p className="text-[11px] text-slate-500">Your answer</p><p className="font-semibold">{q.marked}</p></div>
            <div><p className="text-[11px] text-slate-500">Correct answer</p><p className="font-semibold text-emerald-700">{q.key}</p></div>
            <div><p className="text-[11px] text-slate-500">Time spent</p><p className="font-semibold">{q.secs} sec</p></div>
          </div>
        )}
      </Card>
      <Card title={`${sres.subject} chapters in ${test.name}`}>
        <div className="grid sm:grid-cols-2 gap-x-8 gap-y-3">
          {chapters.map((r) => (
            <div key={r.chapter}>
              <div className="flex justify-between text-xs mb-1"><span className="text-slate-700">{r.chapter}</span><b>{r.c}/{r.t}</b></div>
              <Bar value={(r.c / r.t) * 100} color={r.c / r.t >= 0.7 ? GREEN : r.c / r.t >= 0.45 ? AMBER : RED} />
            </div>
          ))}
        </div>
      </Card>
    </div>
  );
};

// ---------- practice: try the questions you got wrong or left blank again ----------
export const Practice: React.FC<{ questions: QResult[]; storeKey: string }> = ({ questions, storeKey }) => {
  const read = (): Record<number, 'right' | 'wrong'> => { try { return JSON.parse(localStorage.getItem(storeKey) || '{}'); } catch { return {}; } };
  const [done, setDone] = useState<Record<number, 'right' | 'wrong'>>(read);
  const [queue, setQueue] = useState<QResult[]>(questions);
  const [i, setI] = useState(0);
  const [picked, setPicked] = useState<string | null>(null);
  const [checked, setChecked] = useState(false);
  const [round, setRound] = useState<Record<number, 'right' | 'wrong'>>({});
  const save = (d: Record<number, 'right' | 'wrong'>) => { setDone(d); try { localStorage.setItem(storeKey, JSON.stringify(d)); } catch { /* private window */ } };
  if (questions.length === 0) return <Card><p className="text-center text-sm text-slate-600 py-6">Nothing to practise here: every question in this test was answered correctly.</p></Card>;
  const q = queue[i];
  const finished = !q;
  const fixed = questions.filter((x) => done[x.n] === 'right').length;
  if (finished) {
    const wrong = queue.filter((x) => round[x.n] === 'wrong');
    return (
      <Card title="Practice finished">
        <p className="text-sm text-slate-700">This round: <b className="text-emerald-700">{queue.length - wrong.length} right</b>, <b className="text-red-600">{wrong.length} wrong</b>. Questions fixed so far: <b>{fixed} of {questions.length}</b>.</p>
        <div className="mt-4 flex flex-wrap gap-3">
          {wrong.length > 0 && <button onClick={() => { setQueue(wrong); setI(0); setPicked(null); setChecked(false); setRound({}); }} className="px-4 py-2 rounded-xl bg-[#a3161b] text-white text-xs font-semibold">Practise the {wrong.length} I missed again</button>}
          <button onClick={() => { setQueue(questions); setI(0); setPicked(null); setChecked(false); setRound({}); }} className="px-4 py-2 rounded-xl border border-[#ded9cf] text-xs font-semibold text-slate-700">Start over</button>
        </div>
      </Card>
    );
  }
  const p = paperQ(q);
  const check = () => { if (!picked) return; const ok = picked === q.key; setChecked(true); setRound({ ...round, [q.n]: ok ? 'right' : 'wrong' }); save({ ...done, [q.n]: ok ? 'right' : 'wrong' }); };
  const next = () => { setI(i + 1); setPicked(null); setChecked(false); };
  return (
    <Card title={`Practice · question ${i + 1} of ${queue.length}`} right={<span className="text-xs text-slate-500">Fixed so far: <b>{fixed}/{questions.length}</b></span>}>
      <p className="text-sm text-slate-800"><b className="mr-1">Q{i + 1}.</b>{p.text}</p>
      <p className="text-[11px] text-slate-500 mt-1">{(q as QResult & { from?: string }).from ? `${(q as QResult & { from?: string }).from} · ` : ''}{q.subject} · {q.chapter} · you {q.status === 'skipped' ? 'left this blank' : `answered ${q.marked}`} in the test</p>
      <div className="grid sm:grid-cols-2 gap-2 mt-3">
        {p.opts.map((o) => {
          const isKey = checked && o.l === q.key; const isBad = checked && picked === o.l && o.l !== q.key;
          return (
            <button key={o.l} disabled={checked} onClick={() => setPicked(o.l)} className={`text-left rounded-xl border px-3 py-2 text-xs transition ${isKey ? 'border-emerald-400 bg-emerald-50 text-emerald-800 font-semibold' : isBad ? 'border-red-300 bg-red-50 text-red-700' : picked === o.l ? 'border-[#a3161b] bg-[#fff6f4] text-slate-900' : 'border-[#ece4da] text-slate-700 hover:border-[#c28535]'}`}>
              ({o.l}) {o.text}{isKey ? '  ✓' : isBad ? '  ✗ your answer' : ''}
            </button>
          );
        })}
      </div>
      {checked && <p className={`mt-3 text-xs font-semibold ${picked === q.key ? 'text-emerald-700' : 'text-red-600'}`}>{picked === q.key ? 'Correct. Well done.' : `Not quite. The correct answer is ${q.key}.`}</p>}
      {checked && <p className="mt-2 rounded-xl bg-[#fff8f4] border border-[#f0dcd0] p-3 text-xs text-slate-700"><b>Solution.</b> {p.solution}</p>}
      <div className="mt-4 flex gap-3">
        {!checked ? <button disabled={!picked} onClick={check} className="px-4 py-2 rounded-xl bg-[#a3161b] text-white text-xs font-semibold disabled:opacity-50">Check answer</button>
          : <button onClick={next} className="px-4 py-2 rounded-xl bg-[#a3161b] text-white text-xs font-semibold">{i + 1 < queue.length ? 'Next question' : 'Finish'}</button>}
      </div>
    </Card>
  );
};

// ---------- a chapter that needs practice: practise the missed questions, or take a short retest ----------
type DrillQ = QResult & { from: string };
const Retest: React.FC<{ questions: DrillQ[]; storeKey: string }> = ({ questions, storeKey }) => {
  React.useEffect(() => { document.body.setAttribute('data-no-refresh', '1'); return () => document.body.removeAttribute('data-no-refresh'); }, []); // a running test is never reloaded under the student
  const total = Math.max(1, Math.ceil(questions.length * 1.5)) * 60; // 90 seconds a question
  const [answers, setAnswers] = useState<Record<number, string>>({});
  const [secs, setSecs] = useState(total);
  const [done, setDone] = useState(false);
  const best = (() => { try { return (JSON.parse(localStorage.getItem(storeKey) || 'null') as { best: number; max: number } | null); } catch { return null; } })();
  const stateOf = (q: DrillQ) => (!answers[q.n] ? 'skipped' : answers[q.n] === q.key ? 'correct' : 'wrong') as QResult['status'];
  const submit = () => {
    setDone(true);
    const sc = questions.reduce((a, q) => a + (stateOf(q) === 'correct' ? 4 : stateOf(q) === 'wrong' ? -1 : 0), 0);
    try { localStorage.setItem(storeKey, JSON.stringify({ best: Math.max(sc, best?.best ?? -999), max: questions.length * 4 })); } catch { /* private window */ }
  };
  React.useEffect(() => {
    if (done) return;
    const t = window.setInterval(() => setSecs((v) => v - 1), 1000);
    return () => window.clearInterval(t);
  }, [done]);
  React.useEffect(() => { if (secs <= 0 && !done) submit(); }, [secs]); // eslint-disable-line react-hooks/exhaustive-deps
  if (done) {
    const c = questions.filter((q) => stateOf(q) === 'correct').length; const w = questions.filter((q) => stateOf(q) === 'wrong').length;
    const score = c * 4 - w;
    return (
      <div className="space-y-3">
        <Card title="Retest result">
          <p className="text-3xl font-semibold font-heading text-[#a3161b]">{score}<span className="text-lg text-slate-500">/{questions.length * 4}</span></p>
          <p className="text-xs text-slate-600 mt-1"><b className="text-emerald-700">{c} correct</b> · <b className="text-red-600">{w} wrong</b> · <b className="text-amber-600">{questions.length - c - w} blank</b> · +4 for right, −1 for wrong{best ? ` · best so far ${Math.max(score, best.best)}/${best.max}` : ''}</p>
        </Card>
        {questions.map((q) => <QCard key={q.n} q={{ ...q, marked: answers[q.n] || '-', status: stateOf(q) }} show={{ opts: true, key: true, yours: true, solution: stateOf(q) !== 'correct' }} />)}
      </div>
    );
  }
  const mm = String(Math.floor(Math.max(0, secs) / 60)).padStart(2, '0'); const ss = String(Math.max(0, secs) % 60).padStart(2, '0');
  return (
    <div className="space-y-3">
      <div className="flex items-center justify-between rounded-2xl border border-[#ece4da] bg-white px-4 py-2.5">
        <span className="text-xs text-slate-600">{Object.keys(answers).length} of {questions.length} answered{best ? ` · best ${best.best}/${best.max}` : ''}</span>
        <span className={`text-sm font-bold ${secs < 60 ? 'text-red-600' : 'text-slate-900'}`}>{mm}:{ss}</span>
      </div>
      {questions.map((q, i) => {
        const p = paperQ(q);
        return (
          <div key={q.n} className="rounded-2xl border border-[#ece4da] bg-white p-4">
            <p className="text-sm text-slate-800"><b className="mr-1">Q{i + 1}.</b>{p.text}</p>
            <p className="text-[11px] text-slate-500 mt-1">{q.from} · {q.chapter}</p>
            <div className="grid sm:grid-cols-2 gap-2 mt-3">
              {p.opts.map((o) => <button key={o.l} onClick={() => setAnswers({ ...answers, [q.n]: answers[q.n] === o.l ? '' : o.l })} className={`text-left rounded-xl border px-3 py-2 text-xs ${answers[q.n] === o.l ? 'border-[#a3161b] bg-[#fff6f4] text-slate-900' : 'border-[#ece4da] text-slate-700 hover:border-[#c28535]'}`}>({o.l}) {o.text}</button>)}
            </div>
          </div>
        );
      })}
      <button onClick={submit} className="px-5 py-2.5 rounded-xl bg-[#a3161b] text-white text-sm font-semibold">Submit retest</button>
    </div>
  );
};

const ChapterDrill: React.FC<{ student: Student; subject: SubjectName; group: string; chapter: string; mode: 'practice' | 'retest'; onClose: () => void }> = ({ student, subject, group, chapter, mode, onClose }) => {
  // every question of this chapter from the chosen tests; the test's own number is made unique so answers are kept apart
  const pool = useMemo<DrillQ[]>(() => chapterTests(student, subject, chapter, group).flatMap((r, ti) => r.questions.map((q) => ({ ...q, n: (ti + 1) * 1000 + q.n, from: r.test.name }))), [student, subject, chapter, group]);
  const missed = pool.filter((q) => q.status !== 'correct');
  const retest = useMemo(() => [...missed, ...pool.filter((q) => q.status === 'correct')].slice(0, 10).map((q, i) => ({ ...q, n: i + 1 })), [pool]); // eslint-disable-line react-hooks/exhaustive-deps
  const key = `mt-${mode}-${student.id}-${subject}-${chapter}`;
  return createPortal(
    <div className="fixed inset-0 z-[80] bg-black/40 flex items-center justify-center p-4" onClick={onClose}>
      <div className="bg-[#f7f5f1] rounded-3xl p-5 w-full max-w-3xl max-h-[92vh] overflow-y-auto" onClick={(e) => e.stopPropagation()}>
        <div className="flex items-start justify-between gap-3 mb-3">
          <div><h3 className="text-base font-bold font-heading text-slate-900">{mode === 'practice' ? 'Practice' : 'Retest'} · {chapter}</h3><p className="text-xs text-slate-500">{subject} · {mode === 'practice' ? `${missed.length} questions you got wrong or left blank` : `${retest.length} questions, 90 seconds each, +4 right / −1 wrong`}</p></div>
          <button onClick={onClose} className="px-3 py-1.5 rounded-xl border border-[#ded9cf] bg-white text-xs font-semibold text-slate-700">Close</button>
        </div>
        {mode === 'practice' ? <Practice questions={missed} storeKey={key} /> : retest.length ? <Retest questions={retest} storeKey={key} /> : <Card><p className="text-sm text-slate-600">This chapter has no questions in the selected tests.</p></Card>}
      </div>
    </div>,
    document.body,
  );
};

// ---------- the student portal's practice page: every question missed or left blank, from all tests ----------
export const PracticeCenter: React.FC<{ studentId: string }> = ({ studentId }) => {
  const [qs, setQs] = useState<(QResult & { from: string })[] | null>(null);
  const [error, setError] = useState('');
  const [subject, setSubject] = useState('All');
  const [group, setGroup] = useState('All tests');
  const [run, setRun] = useState(0);
  React.useEffect(() => {
    let live = true;
    apiFetch<{ tests: ApiAnalysisTest[] }>(`/online-tests/student/${studentId}/analysis/`)
      .then(({ tests }) => {
        if (!live) return;
        let n = 0;
        setQs(tests.flatMap((t) => t.subjects.flatMap((sub) => sub.questions.filter((q) => q.status !== 'correct').map((q) => ({
          n: ++n, subject: sub.subject as SubjectName, chapter: t.name, status: q.status, marked: q.marked, key: q.key, secs: 0, from: t.name, group: t.group || 'Class tests',
          text: q.text, opts: ['A', 'B', 'C', 'D'].map((l) => ({ l, text: q.options[l] ?? '' })),
        })))));
      })
      .catch((e: any) => live && setError(e?.message || 'Could not load your questions.'));
    return () => { live = false; };
  }, [studentId]);
  if (error) return <Card><p className="py-8 text-center text-sm text-red-700 font-semibold">{error}</p></Card>;
  if (!qs) return <Card><p className="py-8 text-center text-sm text-slate-500">Loading your questions…</p></Card>;
  if (!qs.length) return <Card><p className="py-8 text-center text-sm text-slate-600">Nothing to practise yet. Questions you get wrong or leave blank in a test will collect here.</p></Card>;
  const all = qs as (QResult & { from: string; group: string })[];
  const groups = [...new Set(all.map((q) => q.group))];
  const subjects = [...new Set(all.map((q) => q.subject))];
  const list = all.filter((q) => (subject === 'All' || q.subject === subject) && (group === 'All tests' || q.group === group));
  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center gap-2">
        <span className="text-[11px] font-bold text-slate-500 mr-1">Tests</span>
        {['All tests', ...groups].map((g) => <Chip key={g} active={group === g} onClick={() => { setGroup(g); setRun((r) => r + 1); }}>{groupLabel(g, { batch: '' } as never)}</Chip>)}
      </div>
      <div className="flex flex-wrap items-center gap-2">
        <span className="text-[11px] font-bold text-slate-500 mr-1">Subject</span>
        {['All', ...subjects].map((s) => <Chip key={s} active={subject === s} onClick={() => { setSubject(s); setRun((r) => r + 1); }}>{s}</Chip>)}
      </div>
      <p className="text-xs text-slate-600">{list.length} question{list.length === 1 ? '' : 's'} you got wrong or left blank</p>
      {list.length ? <Practice key={`${group}|${subject}|${run}`} questions={list} storeKey={`mt-practice-all-${studentId}-${group}-${subject}`} /> : <Card><p className="py-6 text-center text-sm text-slate-500">No missed questions here.</p></Card>}
    </div>
  );
};

// ---------- the report card of one test ----------
const gradeOf = (p: number) => (p >= 90 ? 'A+' : p >= 80 ? 'A' : p >= 70 ? 'B+' : p >= 60 ? 'B' : p >= 50 ? 'C' : p >= 35 ? 'D' : 'E');
const TestReportCard: React.FC<{ student: Student; test: TestResult; only?: SubjectName }> = ({ student, test, only }) => {
  const sec = sectionById(student.sectionId);
  const rows = test.subjects.filter((x) => !only || x.subject === only);
  const marks = rows.reduce((a, r) => a + r.marks, 0); const max = rows.reduce((a, r) => a + r.max, 0);
  const percent = max ? Math.round((marks / max) * 1000) / 10 : 0;
  return (
    <Card title={`Report card · ${test.name}${only ? ` · ${only}` : ''}`} right={<button onClick={() => window.print()} className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-xl border border-[#ded9cf] text-xs font-semibold text-slate-700"><Download className="w-3.5 h-3.5" />Print</button>}>
      <dl className="grid sm:grid-cols-4 gap-x-6 gap-y-1 text-xs text-slate-600 mb-4">
        <div><dt className="inline text-slate-500">Student: </dt><dd className="inline font-semibold text-slate-900">{student.name}</dd></div>
        <div><dt className="inline text-slate-500">Section: </dt><dd className="inline font-semibold text-slate-900">{sec?.title}</dd></div>
        <div><dt className="inline text-slate-500">Roll No: </dt><dd className="inline font-semibold text-slate-900">{student.roll}</dd></div>
        <div><dt className="inline text-slate-500">Date: </dt><dd className="inline font-semibold text-slate-900">{test.date}</dd></div>
      </dl>
      <div className="overflow-x-auto">
        <table className="w-full text-xs">
          <thead><tr className="text-left text-slate-500 border-b border-[#f0ebe4]"><th className="py-2 pr-3">Subject</th><th className="pr-3">Marks</th><th className="pr-3">Out of</th><th className="pr-3">%</th><th className="pr-3">Grade</th><th className="pr-3">Correct</th><th className="pr-3">Wrong</th><th>Blank</th></tr></thead>
          <tbody>
            {rows.map((r) => (
              <tr key={r.subject} className="border-b border-[#f7f2ec]">
                <td className="py-2 pr-3 font-semibold text-slate-800"><span className="inline-flex items-center gap-2"><SubjectIcon subject={r.subject} className="w-6 h-6" />{r.subject}</span></td>
                <td className="pr-3 font-semibold">{r.marks}</td><td className="pr-3">{r.max}</td><td className="pr-3">{pct(r.marks, r.max)}%</td><td className="pr-3 font-semibold">{gradeOf(pct(r.marks, r.max))}</td>
                <td className="pr-3 text-emerald-700">{r.correct}</td><td className="pr-3 text-red-600">{r.wrong}</td><td className="text-amber-600">{r.skipped}</td>
              </tr>
            ))}
            <tr className="font-bold text-slate-900"><td className="py-2 pr-3">Total</td><td className="pr-3">{marks}</td><td className="pr-3">{max}</td><td className="pr-3">{percent}%</td><td className="pr-3">{gradeOf(percent)}</td><td colSpan={3} /></tr>
          </tbody>
        </table>
      </div>
      <p className="mt-4 text-xs text-slate-600">{only ? `Whole test: ${test.marks}/${test.max} · ` : ''}Rank <b className="text-slate-900">{test.rank}</b> of {test.classSize} · Percentile <b className="text-slate-900">{test.percentile}</b></p>
    </Card>
  );
};

// ---------- test level (NEET-prep style) ----------
// A test the student wrote online has the full analysis (same page the student sees after submitting). Other tests keep this older view.
const TestAnalysis: React.FC<{ student: Student; testId: string; subject?: SubjectName; onBack: () => void }> = (props) => {
  const t = studentTests(props.student).find((x) => x.id === props.testId);
  const id = Number(props.testId);
  if (isReal(props.student) && t?.kind === 'Online' && t.questions.length > 0 && Number.isInteger(id)) {
    return <OnlineTestAnalysis testId={id} studentId={props.student.id} backLabel="Back" onBack={props.onBack} />;
  }
  return <LegacyTestAnalysis {...props} />;
};
const LegacyTestAnalysis: React.FC<{ student: Student; testId: string; subject?: SubjectName; onBack: () => void }> = ({ student, testId, subject: only, onBack }) => {
  const test = studentTests(student).find((t) => t.id === testId) as TestResult;
  // opened from a chapter: only that subject's part of the test is shown (questions, marks, report card and practice)
  const scoped = useMemo(() => (only ? test.questions.filter((x) => x.subject === only) : test.questions), [test, only]);
  const sres = only ? test.subjects.find((x) => x.subject === only) : undefined;
  const [practiceOn, setPracticeOn] = useState<number[] | null>(null);
  const missed = scoped.filter((x) => x.status !== 'correct');
  const [pickQ, setPickQ] = useState<number | null>(null);
  const [ttab, setTtab] = useState('Overview');
  const [subj, setSubj] = useState<'All' | SubjectName>('All');
  const res = sectionResults(student.sectionId);
  const idx = studentTests(student).findIndex((t) => t.id === testId);
  const classAvg = test.classAvg ?? Math.round(Array.from(res.values()).reduce((a, v) => a + v[idx].percent, 0) / res.size);
  const topper = test.topper ?? Math.max(...Array.from(res.values()).map((v) => v[idx].percent));
  const qs = test.questions.filter((q) => subj === 'All' || q.subject === subj);
  const q = pickQ != null ? test.questions[pickQ] : null;
  const topicRows = useMemo(() => {
    const m = new Map<string, { c: number; t: number; sub: string }>();
    test.questions.forEach((x) => { const k = x.subject + '|' + x.chapter; const v = m.get(k) || { c: 0, t: 0, sub: x.subject }; v.t++; if (x.status === 'correct') v.c++; m.set(k, v); });
    return Array.from(m.entries()).map(([k, v]) => ({ chapter: k.split('|')[1], ...v })).sort((a, b) => a.c / a.t - b.c / b.t);
  }, [test]);
  return (
    <div className="space-y-5">
      <BackButton onClick={onBack} />
      <div className="flex flex-wrap items-baseline gap-3"><h3 className="text-base font-bold font-heading text-slate-900">{test.name}{only ? ` · ${only}` : ''}</h3><span className="text-xs text-slate-500">{test.date} · {test.kind} test{only ? ` · ${only} only` : ''}</span></div>

      <TabBar items={['Overview', 'Question paper', 'Key answer', 'Solution', `Correct (${scoped.filter((x) => x.status === 'correct').length})`, `Incorrect (${scoped.filter((x) => x.status === 'wrong').length})`, `Skipped (${scoped.filter((x) => x.status === 'skipped').length})`, `Practice (${missed.length})`, 'Report card']} value={ttab} onChange={(t) => { if (!t.startsWith('Practice')) setPracticeOn(null); setTtab(t); }} />
      {ttab.startsWith('Practice') && <Practice key={practiceOn ? practiceOn.join(',') : 'all'} storeKey={`mt-practice-${student.id}-${test.id}`} questions={practiceOn ? missed.filter((x) => practiceOn.includes(x.n)) : missed} />}
      {ttab === 'Report card' && <TestReportCard student={student} test={test} only={only} />}
      {ttab !== 'Overview' && !ttab.startsWith('Practice') && ttab !== 'Report card' && (() => {
        const list = ttab === 'Question paper' || ttab === 'Key answer' || ttab === 'Solution' ? scoped : scoped.filter((x) => (ttab.startsWith('Correct') ? x.status === 'correct' : ttab.startsWith('Incorrect') ? x.status === 'wrong' : x.status === 'skipped'));
        const show = ttab === 'Question paper' ? { opts: true } : ttab === 'Key answer' ? { opts: true, key: true } : ttab === 'Solution' ? { opts: true, key: true, solution: true } : { opts: true, key: true, yours: true, solution: ttab.startsWith('Incorrect') };
        return (
          <div className="space-y-3">
            {ttab === 'Key answer' && <Card title="Answer key"><div className="flex flex-wrap gap-2">{scoped.map((x) => <span key={x.n} className="px-2.5 py-1 rounded-lg bg-[#faf6ee] border border-[#ece4da] text-xs"><b>{x.n}</b> · <b className="text-emerald-700">{x.key}</b></span>)}</div></Card>}
            {list.length === 0 ? <Card><p className="text-center text-sm text-slate-500 py-6">No questions here.</p></Card> : list.map((x) => <QCard key={x.n} q={x} show={show} />)}
          </div>
        );
      })()}
      {ttab === 'Overview' && only && sres && <SubjectOfTest test={test} sres={sres} questions={scoped} />}
      {ttab === 'Overview' && !only && <>
      <div className="rounded-3xl bg-white border border-[#ece4da] p-5 grid sm:grid-cols-[auto_1fr] gap-6 items-center">
        <div className="text-center sm:text-left">
          <p className="text-xs text-slate-500">Your score</p>
          <p className="text-4xl font-semibold font-heading text-[#a3161b]">{test.marks}<span className="text-lg text-slate-500">/{test.max}</span></p>
          <p className="text-xs text-slate-500 mt-1">{test.percent}% · +4 correct, -1 wrong</p>
        </div>
        <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
          <StatCard label="Rank" value={test.rank} suffix={`of ${test.classSize}`} />
          <StatCard label="Percentile" value={test.percentile} tone="green" />
          <StatCard label="Accuracy" value={test.accuracy} suffix="% of attempted" tone="gold" />
          <StatCard label="Time taken" value={test.mins} suffix="minutes" tone="slate" />
        </div>
      </div>

      <div className="grid lg:grid-cols-2 gap-5">
        <Card title="You vs class">
          {[['You', test.percent, '#a3161b'], ['Class average', classAvg, '#c28535'], ['Topper', topper, GREEN]].map(([l, v, c]) => (
            <div key={l as string} className="mb-3"><div className="flex justify-between text-xs mb-1"><span className="text-slate-700">{l}</span><b>{v}%</b></div><Bar value={v as number} color={c as string} h="h-2.5" /></div>
          ))}
        </Card>
        <Card title="Question summary">
          <Donut size={140} centre={`${test.correct}`} centreSub="correct" parts={[{ label: 'Correct', v: test.correct, color: GREEN }, { label: 'Wrong', v: test.wrong, color: RED }, { label: 'Unattempted', v: test.skipped, color: GREY }]} />
        </Card>
      </div>

      <Card title="Subject-wise performance">
        <div className="overflow-x-auto">
          <table className="w-full text-xs">
            <thead><tr className="text-left text-slate-500 border-b border-[#f0ebe4]"><th className="py-2 pr-3">Subject</th><th className="pr-3">Marks</th><th className="pr-3">Correct</th><th className="pr-3">Wrong</th><th className="pr-3">Blank</th><th className="pr-3">Accuracy</th><th>Time</th></tr></thead>
            <tbody>
              {test.subjects.map((s) => (
                <tr key={s.subject} className="border-b border-[#f7f2ec]">
                  <td className="py-2 pr-3 font-semibold text-slate-800"><span className="inline-flex items-center gap-2"><SubjectIcon subject={s.subject} className="w-6 h-6" />{s.subject}</span></td><td className="pr-3 font-semibold">{s.marks}/{s.max}</td>
                  <td className="pr-3 text-emerald-700">{s.correct}</td><td className="pr-3 text-red-600">{s.wrong}</td><td className="pr-3 text-amber-600">{s.skipped}</td>
                  <td className="pr-3">{pct(s.correct, s.correct + s.wrong)}%</td><td>{s.mins} min</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Card>

      <Card title="Question palette" right={<div className="flex gap-1.5 flex-wrap"><Chip active={subj === 'All'} onClick={() => setSubj('All')}>All</Chip>{test.subjects.map((s) => <Chip key={s.subject} active={subj === s.subject} onClick={() => setSubj(s.subject)}>{s.subject}</Chip>)}</div>}>
        <div className="flex flex-wrap gap-1.5">
          {qs.map((x) => {
            const i = test.questions.indexOf(x);
            const bg = x.status === 'correct' ? 'bg-emerald-500' : x.status === 'wrong' ? 'bg-red-500' : 'bg-slate-300';
            return <button key={i} onClick={() => setPickQ(i)} className={`w-8 h-8 rounded-lg text-[11px] font-bold text-white ${bg} ${pickQ === i ? 'ring-2 ring-offset-2 ring-[#a3161b]' : ''}`}>{i + 1}</button>;
          })}
        </div>
        <div className="mt-3"><Legend items={[{ label: 'Correct', color: GREEN }, { label: 'Wrong', color: RED }, { label: 'Unattempted', color: GREY }]} /></div>
        {q && (
          <div className="mt-4 rounded-2xl bg-[#fff8f4] border border-[#f0dcd0] p-4 text-sm grid sm:grid-cols-4 gap-3">
            <div><p className="text-[11px] text-slate-500">Question {q.n === 0 ? '' : pickQ! + 1}</p><p className="font-semibold">{q.subject}</p><p className="text-xs text-slate-500">{q.chapter}</p></div>
            <div><p className="text-[11px] text-slate-500">Your answer</p><p className="font-semibold">{q.marked}</p></div>
            <div><p className="text-[11px] text-slate-500">Correct answer</p><p className="font-semibold text-emerald-700">{q.key}</p></div>
            <div><p className="text-[11px] text-slate-500">Time spent</p><p className="font-semibold">{q.secs} sec</p></div>
          </div>
        )}
      </Card>

      <Card title="Topic strengths">
        <div className="grid sm:grid-cols-2 gap-x-8 gap-y-3">
          {topicRows.map((r) => (
            <div key={r.sub + r.chapter}>
              <div className="flex justify-between text-xs mb-1"><span className="text-slate-700">{r.chapter} <span className="text-slate-500">· {r.sub}</span></span><b>{r.c}/{r.t}</b></div>
              <Bar value={(r.c / r.t) * 100} color={r.c / r.t >= 0.7 ? GREEN : r.c / r.t >= 0.45 ? AMBER : RED} />
            </div>
          ))}
        </div>
      </Card>
      </>}
    </div>
  );
};
