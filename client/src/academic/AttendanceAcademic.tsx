import { DatePill } from '../components/DatePill';
// Attendance screens, reading real data from the Django API (see attendanceApi.ts).
import React, { useEffect, useRef, useState } from 'react';
import { Download } from 'lucide-react';
import { usePS } from './persist';
import { DraftBar, PALBtn, useAttendanceDraft } from './attendanceDraft';
import {
  DayCode, StaffOverview, StudentRow, downloadCsv, fetchAllStaff, fetchAllStudents, getStaffOverview, getStudentLeaderboard, getStudentOverview, leaderboardCsvPath,
  isoDate, prevWorkday, saveStudentMarks, saveStaffMarks, StaffRow,
} from './attendanceApi';
import { AMBER, Avatar, Bar, BarChart, Card, Chip, Donut, Empty, GREEN, GroupIcon, Legend, PageHead, PeopleModal, PersonRow, PickCard, RED, StandardIcon, StatCard, SubjectIcon } from './ui';

type Nav =
  | { v: 'home' }
  | { v: 'students' }
  | { v: 'std'; std: string }
  | { v: 'sec'; classId: number; std: string }
  | { v: 'teachers'; group: 'Teaching' | 'Non-Teaching' };

const STD_LABEL: Record<string, string> = { '11': '11th - Standard', '12': '12th - Standard', LT: 'LT - Long Term' };
const stdLabel = (std: string) => STD_LABEL[std] ?? std;
const stdTitle = (std: string) => STD_LABEL[std] ?? `${std} - Standard`;
const range = ['day', 'week', 'month', 'year'] as const;
const RANGE_LABEL: Record<(typeof range)[number], string> = { day: 'Day', week: 'Week', month: 'Month', year: 'Year' };
const STAFF_TYPE = { Teaching: 'TEACHING', 'Non-Teaching': 'NON_TEACHING' } as const;
const pctOf = (a: number, b: number) => (b ? Math.round((a / b) * 100) : 0);

/** Loads with a reload() that re-runs the query, e.g. after marking. */
function useLoad<T>(fn: () => Promise<T>, deps: unknown[]) {
  const [version, setVersion] = useState(0);
  const [data, setData] = useState<T | null>(null);
  const [error, setError] = useState<string | null>(null);
  useEffect(() => {
    let live = true;
    setError(null);
    fn().then((d) => { if (live) setData(d); }).catch((e: Error) => { if (live) setError(e.message || 'Could not load'); });
    return () => { live = false; };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [...deps, version]);
  return { data, error, reload: () => setVersion((v) => v + 1) };
}

const Problem: React.FC<{ error: string }> = ({ error }) => <Empty text={`Could not load attendance: ${error}`} />;

const studentPersonRows = (list: StudentRow[]): PersonRow[] =>
  list.map((s) => ({ id: String(s.id), name: s.name, sub: `${s.class_code} · Roll ${s.roll_number}`, status: s.status ?? undefined }));


// Students ranked by attendance over a week, month or year. Each row can be downloaded as its own CSV.
const SPAN_DAYS = { week: 7, month: 30, year: 365 } as const;
const StudentLeaderboard: React.FC = () => {
  const [span, setSpan] = useState<keyof typeof SPAN_DAYS>('month');
  const [busy, setBusy] = useState(false);
  const [dlError, setDlError] = useState<string | null>(null);
  const board = useLoad(() => {
    const to = new Date();
    const from = new Date();
    from.setDate(to.getDate() - SPAN_DAYS[span]);
    return getStudentLeaderboard(isoDate(from), isoDate(to));
  }, [span]);
  const data = board.data;
  const download = async (path: string, name: string) => {
    setBusy(true);
    setDlError(null);
    try { await downloadCsv(path, name); } catch (e) { setDlError((e as Error).message || 'Download failed'); } finally { setBusy(false); }
  };
  return (
    <Card title="Student leaderboard" right={
      <div className="flex items-center gap-2">
        {(Object.keys(SPAN_DAYS) as (keyof typeof SPAN_DAYS)[]).map((k) => <Chip key={k} active={span === k} onClick={() => setSpan(k)}>{k[0].toUpperCase() + k.slice(1)}</Chip>)}
        {data && data.students.length > 0 && (
          <button disabled={busy} onClick={() => download(leaderboardCsvPath(data.from, data.to), `attendance-leaderboard-${data.from}-to-${data.to}.csv`)}
            className="inline-flex items-center gap-1 px-3 py-1.5 rounded-xl bg-[#a3161b] text-white text-xs font-semibold disabled:opacity-40"><Download className="w-3.5 h-3.5" />All (CSV)</button>
        )}
      </div>}>
      {board.error && <Empty text={`Could not load the leaderboard: ${board.error}`} />}
      {dlError && <Empty text={dlError} />}
      {!data && !board.error && <Empty text="Loading leaderboard…" />}
      {data && data.students.length === 0 && <Empty text="No students yet." />}
      {data && data.students.length > 0 && (
        <div className="overflow-x-auto">
          <table className="w-full text-sm">
            <thead><tr className="text-left text-xs text-slate-500 border-b border-[#f0ebe4]">
              <th className="py-2 pr-3 w-12">Rank</th><th className="pr-3">Student</th><th className="pr-3">Present</th><th className="pr-3">Leave</th><th className="pr-3">Absent</th><th className="pr-3 w-44">Attendance</th><th className="pr-1 w-12 text-right">CSV</th>
            </tr></thead>
            <tbody>
              {data.students.map((r) => (
                <tr key={r.id} className="border-b border-[#f7f3ee]">
                  <td className="py-2 pr-3 font-bold text-slate-700">{r.rank}</td>
                  <td className="pr-3"><b className="text-slate-900">{r.name}</b><span className="block text-[11px] text-slate-500">{r.class_code} · Roll {r.roll_number}</span></td>
                  <td className="pr-3 font-semibold text-emerald-700">{r.present}</td>
                  <td className="pr-3 font-semibold text-amber-600">{r.leave}</td>
                  <td className="pr-3 font-semibold text-red-600">{r.absent}</td>
                  <td className="pr-3"><div className="flex items-center gap-2"><Bar value={r.percent_present} color={r.percent_present >= 90 ? GREEN : r.percent_present >= 75 ? AMBER : RED} /><span className="text-xs w-10 text-right">{r.percent_present}%</span></div></td>
                  <td className="pr-1 text-right">
                    <button disabled={busy} title={`Download ${r.name}'s attendance`} onClick={() => download(leaderboardCsvPath(data.from, data.to, r.id), `attendance-${r.class_code}-roll-${r.roll_number}-${data.from}-to-${data.to}.csv`)}
                      className="p-1.5 rounded-lg border border-[#ded9cf] text-slate-600 hover:text-[#a3161b] hover:border-[#d9a85a] disabled:opacity-40"><Download className="w-3.5 h-3.5" /></button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </Card>
  );
};

export const AttendanceAcademic: React.FC<{ onExit: () => void }> = ({ onExit }) => {
  const [nav, setNav] = usePS<Nav>('attendance', 'nav', { v: 'home' });
  const [day] = useState(() => prevWorkday());
  const dateIso = isoDate(day);
  const todayIso = isoDate(new Date());
  const [pop, setPop] = useState<{ title: string; rows: PersonRow[]; initial: 'P' | 'A' | 'L' | 'all' } | null>(null);
  const popup = pop && <PeopleModal title={pop.title} rows={pop.rows} initial={pop.initial} onClose={() => setPop(null)} />;

  const overview = useLoad(() => getStudentOverview(dateIso), [dateIso]);
  const staffToday = useLoad(async () => {
    const [t, n] = await Promise.all([getStaffOverview(todayIso, 'day', 'TEACHING'), getStaffOverview(todayIso, 'day', 'NON_TEACHING')]);
    return { present: t.present + n.present, total: t.total_staff + n.total_staff };
  }, [todayIso]);

  const showStudents = async (title: string, status: DayCode, initial: 'P' | 'A' | 'L') => {
    const rows = await fetchAllStudents({ date: dateIso, status });
    setPop({ title, rows: studentPersonRows(rows), initial });
  };

  const home = () => setNav({ v: 'home' });
  const o = overview.data;

  if (nav.v === 'home') {
    return (
      <div className="space-y-6 max-w-7xl mx-auto">
        {popup}
        <PageHead title="Attendance" sub="Manchester PU College · students, staff and classrooms" onBack={onExit} />
        {overview.error && <Problem error={overview.error} />}
        <div className="grid grid-cols-2 lg:grid-cols-4 gap-3">
          <StatCard label="Students present" value={o?.present ?? 0} suffix={`${o?.percent_of_total ?? 0}% of ${o?.total_students ?? 0}`} tone="green" onClick={() => showStudents('Students present', 'P', 'P')} />
          <StatCard label="Students absent" value={o?.absent ?? 0} onClick={() => showStudents('Students absent', 'A', 'A')} />
          <StatCard label="Students on leave" value={o?.leave ?? 0} tone="gold" onClick={() => showStudents('Students on leave', 'L', 'L')} />
          <StatCard label="Staff present today" value={staffToday.data?.present ?? 0} suffix={`of ${staffToday.data?.total ?? 0}`} tone="slate"
            onClick={async () => {
              const rows = await fetchAllStaff({ status: 'P' });
              setPop({ title: 'Staff present today', initial: 'P', rows: rows.map((s) => ({ id: String(s.id), name: s.name, sub: s.department, status: 'P' as const })) });
            }} />
        </div>
        <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
          <PickCard icon={<GroupIcon kind="section" />} title="Students" lines={['College overall', 'Class, section and P / A / L']} onClick={() => setNav({ v: 'students' })} />
          <PickCard icon={<GroupIcon kind="class" />} title="Teachers and staff" lines={['Overall and subject-wise', 'Teaching and non-teaching']} onClick={() => setNav({ v: 'teachers', group: 'Teaching' })} />
        </div>
      </div>
    );
  }

  if (nav.v === 'students') {
    const standards = o?.by_standard ?? [];
    return (
      <div className="space-y-6 max-w-7xl mx-auto">
        {popup}
        <PageHead title="Students attendance" sub={`College overall · ${day.toLocaleDateString('en-GB', { day: 'numeric', month: 'short', year: 'numeric' })}`} onBack={home} crumbs={[{ label: 'Attendance', onClick: home }, { label: 'Students' }]} />
        {overview.error && <Problem error={overview.error} />}
        {o && (
          <Card>
            <Donut centre={`${o.percent_of_total}%`} centreSub="present"
              parts={[
                { label: 'Present', v: o.present, color: GREEN, onClick: () => showStudents('Students present', 'P', 'P') },
                { label: 'Leave', v: o.leave, color: AMBER, onClick: () => showStudents('Students on leave', 'L', 'L') },
                { label: 'Absent', v: o.absent, color: RED, onClick: () => showStudents('Students absent', 'A', 'A') },
              ]} />
          </Card>
        )}
        <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
          {standards.map((s) => (
            <PickCard key={s.standard} icon={<StandardIcon id={s.standard} />} title={stdTitle(s.standard)}
              lines={[`${s.sections} sections · ${s.students} students`, `Present ${s.percent_present}% (${s.present}/${s.marked})`]}
              onClick={() => setNav({ v: 'std', std: s.standard })} />
          ))}
        </div>
        {o && o.total_students === 0 && <Empty text="No students yet. Seed test data or add students in the database." />}
        <StudentLeaderboard />
      </div>
    );
  }

  if (nav.v === 'std') {
    const sections = (o?.by_section ?? []).filter((s) => s.standard === nav.std);
    return (
      <div className="space-y-6 max-w-7xl mx-auto">
        <PageHead title={stdTitle(nav.std)} sub="Choose a section" onBack={() => setNav({ v: 'students' })} crumbs={[{ label: 'Attendance', onClick: home }, { label: 'Students', onClick: () => setNav({ v: 'students' }) }, { label: stdLabel(nav.std) }]} />
        <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-4 gap-4">
          {sections.map((s) => (
            <PickCard key={s.class_id} icon={<GroupIcon kind="section" />} title={s.name}
              lines={[s.stream || 'Section', `P ${s.present} of ${s.marked} marked`]} badge={`${s.percent_present}%`}
              onClick={() => setNav({ v: 'sec', classId: s.class_id, std: nav.std })} />
          ))}
        </div>
      </div>
    );
  }

  if (nav.v === 'sec') {
    const section = (o?.by_section ?? []).find((s) => s.class_id === nav.classId);
    return <SectionList classId={nav.classId} title={section?.name ?? 'Section'} sub={section ? `${section.stream || ''} · ${section.students} students` : ''}
      onBack={() => setNav({ v: 'std', std: nav.std })} onHome={home} />;
  }

  // Teachers and staff
  const g = nav.group;
  return <StaffScreen group={g} onGroup={(x) => setNav({ v: 'teachers', group: x })} onHome={home} />;
};

const SectionList: React.FC<{ classId: number; title: string; sub: string; onBack: () => void; onHome: () => void }> = ({ classId, title, sub, onBack, onHome }) => {
  const [date, setDate] = useState(prevWorkday());
  const dateIso = isoDate(date);
  const [rows, setRows] = useState<StudentRow[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [pop, setPop] = useState<DayCode | null>(null);

  useEffect(() => {
    let live = true;
    // Keep the current rows on screen while the next date loads, so the list never goes blank.
    fetchAllStudents({ school_class: String(classId), date: dateIso })
      .then((r) => { if (live) setRows(r); })
      .catch((e: Error) => { if (live) setError(e.message || 'Could not load'); });
    return () => { live = false; };
  }, [classId, dateIso]);

  const dr = useAttendanceDraft(`att-draft:student:${classId}:${dateIso}`);
  const [busy, setBusy] = useState(false);
  const [note, setNote] = useState<string | null>(null);
  const shown = (s: StudentRow): DayCode | null => dr.draft[s.id] ?? s.status;
  const counts = (rows ?? []).reduce((a, s) => { const c = shown(s); if (c === 'P') a.p++; else if (c === 'A') a.a++; else if (c === 'L') a.l++; return a; }, { p: 0, a: 0, l: 0 });

  // Marks stay a draft on screen until Save attendance sends them all at once.
  const save = async () => {
    setBusy(true);
    setError(null);
    try {
      const entries = Object.entries(dr.draft).map(([id, status]) => ({ student: Number(id), status }));
      await saveStudentMarks(dateIso, entries);
      setRows((list) => (list ?? []).map((x) => (dr.draft[x.id] ? { ...x, status: dr.draft[x.id] } : x)));
      dr.clear();
      setNote(`Attendance saved for ${entries.length} student${entries.length === 1 ? '' : 's'}.`);
    } catch (e) {
      setError((e as Error).message || 'Could not save attendance');
    } finally { setBusy(false); }
  };

  const label = (k: DayCode) => (k === 'P' ? 'Present' : k === 'A' ? 'Absent' : 'On leave');

  return (
    <div className="space-y-5 max-w-7xl mx-auto">
      {pop && <PeopleModal title={`${title} · ${label(pop)} · ${date.toLocaleDateString('en-GB', { day: 'numeric', month: 'short' })}`} initial={pop as 'P' | 'A' | 'L'} rows={studentPersonRows(rows ?? [])} onClose={() => setPop(null)} />}
      <PageHead title={title} sub={sub} onBack={onBack} crumbs={[{ label: 'Attendance', onClick: onHome }, { label: 'Students', onClick: onBack }, { label: title }]}
        right={<DatePill value={date} onChange={setDate} />} />
      {error && <Problem error={error} />}
      <div className="grid grid-cols-3 gap-3">
        <StatCard label="Present (P)" value={counts.p} tone="green" onClick={() => setPop('P')} />
        <StatCard label="Absent (A)" value={counts.a} onClick={() => setPop('A')} />
        <StatCard label="Leave (L)" value={counts.l} tone="gold" onClick={() => setPop('L')} />
      </div>
      <DraftBar count={dr.count} busy={busy} message={note} onSave={save} onDiscard={() => { dr.clear(); setNote(null); }} />
      <Card title="Student list" right={
        <span className="inline-flex items-center gap-3 text-[11px] text-slate-500">
          tap P / A / L to mark
          {(rows ?? []).length > 0 && <button onClick={() => dr.setMany((rows ?? []).filter((x) => x.status !== 'P' || dr.draft[x.id]).map((x) => x.id), 'P')} className="font-semibold text-[#a3161b]">Mark all present</button>}
        </span>}>
        {rows === null && !error && <Empty text="Loading students…" />}
        {rows !== null && rows.length === 0 && <Empty text="No students in this section." />}
        <ul className="divide-y divide-[#f3ede6]">
          {(rows ?? []).map((s) => (
            <li key={s.id} className="py-2.5 flex items-center gap-3">
              <span className="w-6 text-xs text-slate-500 text-right">{s.roll_number}</span>
              <Avatar name={s.name} pid={String(s.id)} size={38} square />
              <span className="min-w-0 flex-1"><b className="block text-sm text-slate-900 truncate">{s.name}</b><span className="text-[11px] text-slate-500">Roll {s.roll_number}</span></span>
              <PALBtn current={shown(s)} drafted={dr.draft[s.id] != null} onPick={(k) => { setNote(null); dr.set(s.id, k); }} />
            </li>
          ))}
        </ul>
      </Card>
    </div>
  );
};

// Mark teachers or staff for one date: P / A / L as a draft, then Save attendance.
const StaffMarking: React.FC<{ group: 'Teaching' | 'Non-Teaching'; onSaved: () => void }> = ({ group, onSaved }) => {
  const [date, setDate] = useState(prevWorkday());
  const dateIso = isoDate(date);
  const type = STAFF_TYPE[group];
  const [rows, setRows] = useState<StaffRow[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [note, setNote] = useState<string | null>(null);
  const dr = useAttendanceDraft(`att-draft:staff:${type}:${dateIso}`);

  useEffect(() => {
    let live = true;
    setError(null);
    fetchAllStaff({ date: dateIso, staff_type: type })
      .then((r) => { if (live) setRows(r); })
      .catch((e: Error) => { if (live) setError(e.message || 'Could not load'); });
    return () => { live = false; };
  }, [dateIso, type]);

  const shown = (t: StaffRow): DayCode | null => dr.draft[t.id] ?? t.status;
  const save = async () => {
    setBusy(true);
    setError(null);
    try {
      const entries = Object.entries(dr.draft).map(([id, status]) => ({ teacher: Number(id), status }));
      await saveStaffMarks(dateIso, entries);
      setRows((list) => (list ?? []).map((x) => (dr.draft[x.id] ? { ...x, status: dr.draft[x.id] } : x)));
      dr.clear();
      setNote(`Attendance saved for ${entries.length} staff.`);
      onSaved();
    } catch (e) {
      setError((e as Error).message || 'Could not save attendance');
    } finally { setBusy(false); }
  };
  const count = (c: DayCode) => (rows ?? []).filter((t) => shown(t) === c).length;

  return (
    <div className="space-y-3">
      <DraftBar count={dr.count} busy={busy} message={note} onSave={save} onDiscard={() => { dr.clear(); setNote(null); }} />
      {error && <Problem error={error} />}
      <Card title={`Mark ${group.toLowerCase()} staff`} right={
        <span className="inline-flex items-center gap-3">
          <span className="text-[11px] text-slate-500">P {count('P')} · A {count('A')} · L {count('L')}</span>
          {(rows ?? []).length > 0 && <button onClick={() => dr.setMany((rows ?? []).filter((x) => shown(x) !== 'P').map((x) => x.id), 'P')} className="text-[11px] font-semibold text-[#a3161b]">Mark all present</button>}
          <DatePill value={date} onChange={(d) => { setDate(d); setNote(null); }} />
        </span>}>
        {rows === null && !error && <Empty text="Loading staff…" />}
        {rows !== null && rows.length === 0 && <Empty text="No staff in this group yet." />}
        <ul className="divide-y divide-[#f3ede6]">
          {(rows ?? []).map((t) => (
            <li key={t.id} className="py-2.5 flex items-center gap-3">
              <Avatar name={t.name} pid={String(t.id)} size={38} square />
              <span className="min-w-0 flex-1"><b className="block text-sm text-slate-900 truncate">{t.name}</b><span className="text-[11px] text-slate-500">{t.department || t.employee_code}</span></span>
              <PALBtn current={shown(t)} drafted={dr.draft[t.id] != null} onPick={(k) => { setNote(null); dr.set(t.id, k); }} />
            </li>
          ))}
        </ul>
      </Card>
    </div>
  );
};

const StaffScreen: React.FC<{ group: 'Teaching' | 'Non-Teaching'; onGroup: (g: 'Teaching' | 'Non-Teaching') => void; onHome: () => void }> = ({ group, onGroup, onHome }) => {
  const [period, setPeriod] = useState<(typeof range)[number]>('week');
  const today = isoDate(new Date());
  const data = useLoad(() => getStaffOverview(today, period, STAFF_TYPE[group]), [today, period, group]);
  const [pop, setPop] = useState<{ title: string; rows: PersonRow[]; initial: 'P' | 'A' | 'L' | 'all' } | null>(null);
  const s: StaffOverview | null = data.data;
  // null = first subject shown by default; 'ALL' = every staff member; otherwise a subject name.
  const [dept, setDept] = useState<string | null>(null);
  const tableRef = useRef<HTMLDivElement>(null);
  const pickDept = (d: string) => {
    setDept(d);
    requestAnimationFrame(() => tableRef.current?.scrollIntoView({ behavior: 'smooth', block: 'start' }));
  };
  const marked = s ? s.present + s.leave + s.absent : 0;
  const popup = pop && <PeopleModal title={pop.title} rows={pop.rows} initial={pop.initial} onClose={() => setPop(null)} />;

  const openList = (title: string, code: 'P' | 'A' | 'L' | 'all') => {
    if (!s) return;
    const rows: PersonRow[] = s.staff
      .map((t) => {
        const n = code === 'P' ? t.present : code === 'L' ? t.leave : code === 'A' ? t.absent : t.present + t.leave + t.absent;
        return { id: String(t.id), name: t.name, sub: t.department, status: code === 'all' ? undefined : code, note: code === 'all' ? `${t.percent_present}%` : `${n} days` };
      })
      .filter((r) => code === 'all' || parseInt(r.note ?? '0', 10) > 0);
    setPop({ title, rows, initial: code });
  };

  const depts = Array.from(new Set((s?.staff ?? []).map((t) => t.department).filter(Boolean)));
  type OverviewStaff = NonNullable<StaffOverview['staff']>[number];
  const staffTable = (list: OverviewStaff[]) => (
    <div className="overflow-x-auto">
      <table className="w-full text-sm">
        <thead><tr className="text-left text-xs text-slate-500 border-b border-[#f0ebe4]"><th className="py-2 pr-3">Staff</th><th className="pr-3">Present</th><th className="pr-3">Leave</th><th className="pr-3">Absent</th><th className="pr-3 w-36">Attendance</th></tr></thead>
        <tbody>
          {list.map((t) => (
            <tr key={t.id} className="border-b border-[#f7f3ee]">
              <td className="py-2 pr-3"><b className="text-slate-900">{t.name}</b><span className="block text-[11px] text-slate-500">{t.department || t.employee_code}</span></td>
              <td className="pr-3 font-semibold text-emerald-700">{t.present}</td>
              <td className="pr-3 font-semibold text-amber-600">{t.leave}</td>
              <td className="pr-3 font-semibold text-red-600">{t.absent}</td>
              <td className="pr-3"><div className="flex items-center gap-2"><Bar value={t.percent_present} color={t.percent_present >= 90 ? GREEN : t.percent_present >= 75 ? AMBER : RED} /><span className="text-xs w-10 text-right">{t.percent_present}%</span></div></td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );

  return (
    <div className="space-y-6 max-w-7xl mx-auto">
      {popup}
      <PageHead title="Teachers and staff attendance" sub="Overall and by subject" onBack={onHome} crumbs={[{ label: 'Attendance', onClick: onHome }, { label: 'Staff' }]} />
      <div className="flex gap-2">
        {(['Teaching', 'Non-Teaching'] as const).map((x) => <Chip key={x} active={group === x} onClick={() => onGroup(x)}>{x}</Chip>)}
      </div>
      <StaffMarking group={group} onSaved={data.reload} />
      <div className="flex gap-2">
        {range.map((r) => <Chip key={r} active={period === r} onClick={() => setPeriod(r)}>{RANGE_LABEL[r]}</Chip>)}
      </div>
      {data.error && <Problem error={data.error} />}
      <div className="grid grid-cols-2 lg:grid-cols-4 gap-3">
        <StatCard label="Average attendance" value={s?.average_percent_present ?? 0} suffix="% present" tone="green" onClick={() => openList('All staff', 'all')} />
        <StatCard label="Present" value={s?.present ?? 0} suffix="staff-days" tone="slate" onClick={() => openList('Present', 'P')} />
        <StatCard label="Leave" value={s?.leave ?? 0} tone="gold" onClick={() => openList('On leave', 'L')} />
        <StatCard label="Absent" value={s?.absent ?? 0} onClick={() => openList('Absent', 'A')} />
      </div>
      {s && period === 'day' && (
        <Card title="Today">
          <Donut centre={`${pctOf(s.present, marked)}%`} centreSub="present"
            parts={[{ label: 'Present', v: s.present, color: GREEN, onClick: () => openList('Present', 'P') }, { label: 'Leave', v: s.leave, color: AMBER, onClick: () => openList('On leave', 'L') }, { label: 'Absent', v: s.absent, color: RED, onClick: () => openList('Absent', 'A') }]} />
        </Card>
      )}
      {s && period !== 'day' && (
        <Card title="Last 7 days" right={<Legend items={[{ label: 'Present', color: GREEN }, { label: 'Leave', color: AMBER }, { label: 'Absent', color: RED }]} />}>
          <BarChart data={s.last_7_days.map((d) => ({ label: d.date.slice(5), title: `${d.date}: ${d.present} present, ${d.leave} leave, ${d.absent} absent`, parts: [{ v: d.present, color: GREEN }, { v: d.leave, color: AMBER }, { v: d.absent, color: RED }] }))} />
        </Card>
      )}
      {s && depts.length > 0 && (
        <>
          <h3 className="text-sm font-bold font-heading text-slate-900">By subject</h3>
          <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-5 gap-4">
            {depts.map((d) => {
              const list = s.staff.filter((t) => t.department === d);
              const pr = list.reduce((a, t) => a + t.present, 0);
              const tot = list.reduce((a, t) => a + t.present + t.leave + t.absent, 0);
              const pc = pctOf(pr, tot);
              return (
                <button key={d} type="button" aria-pressed={(dept === null ? depts[0] : dept) === d} onClick={() => pickDept(d)}
                  className={`mt-tile-card rounded-2xl bg-white p-4 flex flex-col gap-3 text-left cursor-pointer hover:shadow-md focus:outline-none focus-visible:ring-2 focus-visible:ring-[#a3161b] ${(dept === null ? depts[0] : dept) === d ? 'ring-2 ring-[#a3161b]' : ''}`}>
                  <SubjectIcon subject={d} className="w-14 h-14" />
                  <div><p className="text-sm font-bold font-heading text-slate-900">{d}</p><p className="text-[11px] text-slate-500">{list.length} staff</p></div>
                  <div><div className="flex justify-between text-[10px] text-slate-500 mb-1"><span>Attendance</span><b className="text-slate-800">{pc}%</b></div><Bar value={pc} color={pc >= 90 ? GREEN : pc >= 75 ? AMBER : RED} h="h-1.5" /></div>
                </button>
              );
            })}
          </div>
        </>
      )}
      <div ref={tableRef}>
        {(() => {
          const active = dept === null ? depts[0] ?? null : dept === 'ALL' ? null : dept;
          const list = s ? (active ? s.staff.filter((t) => t.department === active) : s.staff) : [];
          const pr = list.reduce((a, t) => a + t.present, 0);
          const le = list.reduce((a, t) => a + t.leave, 0);
          const ab = list.reduce((a, t) => a + t.absent, 0);
          const pc = pctOf(pr, pr + le + ab);
          return (
            <Card title={active ? `${active} · staff-wise attendance` : 'Staff-wise attendance (all staff)'}
              right={active ? <button onClick={() => setDept('ALL')} className="text-xs font-semibold text-[#a3161b]">Show all staff</button> : undefined}>
              {!s && !data.error && <Empty text="Loading staff…" />}
              {s && s.staff.length === 0 && <Empty text="No staff in this group yet." />}
              {s && s.staff.length > 0 && (
                <>
                  {active && (
                    <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 mb-4">
                      <div className="rounded-xl bg-[#faf7f2] p-3"><p className="text-[11px] text-slate-500">Staff</p><p className="text-lg font-bold text-slate-900">{list.length}</p></div>
                      <div className="rounded-xl bg-[#faf7f2] p-3"><p className="text-[11px] text-slate-500">Present · staff-days</p><p className="text-lg font-bold text-emerald-700">{pr}</p></div>
                      <div className="rounded-xl bg-[#faf7f2] p-3"><p className="text-[11px] text-slate-500">Leave / Absent</p><p className="text-lg font-bold text-slate-900"><span className="text-amber-600">{le}</span> / <span className="text-red-600">{ab}</span></p></div>
                      <div className="rounded-xl bg-[#faf7f2] p-3"><p className="text-[11px] text-slate-500">Subject attendance</p><p className="text-lg font-bold text-slate-900">{pc}%</p></div>
                    </div>
                  )}
                  {list.length === 0 ? <Empty text="No staff in this subject." /> : staffTable(list)}
                </>
              )}
            </Card>
          );
        })()}
      </div>
    </div>
  );
};
