import React, { useCallback, useEffect, useMemo, useState } from 'react';
import { Eye, RefreshCw, X } from 'lucide-react';
import { uploadPhoto } from './store';
import { useLatestRequest } from './latest';
import { apiFetch } from '../services/api';
import { useAuth } from '../context/AuthContext';
import { showToast } from '../utils/toast';
import { doneOpen, gotoDetail, hasReturn, peekOpen, returnBack, usePS } from './persist';
import {
  Period, Staff, Status, attendanceSeries, checkIn, dayName, pct, staffPeriodStats, staffStatus,
} from './sampleData';
import {
  Avatar, Bar, BarChart, Card, Chip, Donut, EditableCard, Empty, GREEN, AMBER, RED, GREY, Legend,
  PageHead, PeopleModal, PersonRow, PhotoBox, Pill, ResetPasswordButton, StatCard, SubjectIcon, TabBar,
} from './uiPeople';

/** Today's attendance of one person: P / A / L when it was marked, N when nobody has marked it yet. */
const dayCode = (word?: string): 'P' | 'A' | 'L' | 'N' => (word === 'PRESENT' ? 'P' : word === 'ABSENT' ? 'A' : word === 'LEAVE' ? 'L' : 'N');
const TodayPill: React.FC<{ status: 'P' | 'A' | 'L' | 'N' }> = ({ status }) => (
  <Pill tone={status === 'P' ? 'green' : status === 'A' ? 'red' : status === 'L' ? 'amber' : 'grey'}>
    {status === 'P' ? 'Present' : status === 'A' ? 'Absent' : status === 'L' ? 'On leave' : 'Not marked'}
  </Pill>
);

interface ApiDepartment {
  id: string;
  branch_id: string | null;
  name: string;
  code: string;
  hod_user_id: string | null;
  hod_name?: string | null;
}

interface ApiTeacher {
  id: string;
  user_id: string;
  employee_id: string;
  name: string;
  phone: string | null;
  email: string | null;
  department_id: string | null;
  department_name: string | null;
  designation: string;
  qualification: string | null;
  specialization: string | null;
  experience_years: number;
  is_hod: number;
  is_active: number;
  is_absent_today?: boolean;
  attendance_status?: string;
  avatar_url?: string | null;
  photo_url?: string | null;
  joining_date?: string | null;
}

interface ApiNonTeaching {
  id: string;
  role: string;
  staff_category: string | null;
  username: string;
  email: string | null;
  name: string;
  phone: string | null;
  avatar_url: string | null;
  is_active: number;
  attendance_status: string;
  department_id?: string | null;
  department_name?: string | null;
}

interface ApiTimetableSlot {
  id: string;
  day_of_week: string;
  period_number: number;
  start_time: string;
  end_time: string;
  subject_name: string;
  class_name: string;
  section_name: string;
  room_number: string;
}

type StaffRecord =
  | { kind: 'teaching'; id: string; deptId: string; deptName: string; name: string; designation: string; isHod: boolean; status: 'P' | 'A' | 'L' | 'N'; raw: ApiTeacher }
  | { kind: 'non-teaching'; id: string; deptId: string; deptName: string; name: string; designation: string; isHod: boolean; status: 'P' | 'A' | 'L' | 'N'; raw: ApiNonTeaching };

type Nav =
  | { v: 'home' }
  | { v: 'dept'; deptId: string; tab?: string }
  | { v: 'staff'; kind: 'teaching' | 'non-teaching'; id: string; tab?: string };

const photoOf = (r: StaffRecord) => (r.kind === 'teaching' ? r.raw.photo_url || r.raw.avatar_url : r.raw.avatar_url);

const PERIODS: { key: Period; label: string }[] = [
  { key: 'day', label: 'Day' },
  { key: 'week', label: 'Week' },
  { key: 'month', label: 'Month' },
  { key: 'year', label: 'Year' },
];

// Support staff not linked to any department are listed together under this tile.
const NON_TEACHING_DEPT_ID = '__non_teaching__';
const HOD_DESIGNATION = 'Professor & HOD';
type AddKind = 'hod' | 'teaching' | 'non-teaching';

export const StaffsAcademic: React.FC<{ onExit: () => void; onManage?: () => void; lockDept?: string }> = ({ onExit, onManage, lockDept }) => {
  const { user, currentBranch } = useAuth();
  const branchId = currentBranch?.id || '';
  const open = peekOpen('staff');
  const [navRaw, setNavRaw] = usePS<Nav>('staffs', 'nav', { v: 'home' });
  const [via, setVia] = usePS<boolean>('staffs', 'via', false, open ? true : undefined);
  useEffect(() => { if (open) doneOpen('staff'); }, []); // eslint-disable-line react-hooks/exhaustive-deps

  const [departments, setDepartments] = useState<ApiDepartment[]>([]);
  const [teachers, setTeachers] = useState<ApiTeacher[]>([]);
  const [nonTeaching, setNonTeaching] = useState<ApiNonTeaching[]>([]);
  const [designations, setDesignations] = useState<string[]>(['Faculty', 'Senior Faculty', 'HOD']);
  const [categories, setCategories] = useState<string[]>(['Floor In Charge', 'Cleaning', 'Bus', 'Warden', 'Mess']);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [adding, setAdding] = useState<{ kind: AddKind; deptId: string } | null>(null);
  const [pop, setPop] = useState<{ title: string; rows: PersonRow[]; initial: 'P' | 'A' | 'L' | 'all' } | null>(null);

  const canManage = ['ADMIN', 'PRINCIPAL', 'HOD'].includes(user?.role || '');
  const isAdminOrPrincipal = ['ADMIN', 'PRINCIPAL'].includes(user?.role || '');
  void onManage;

  const loadDataLatest = useLatestRequest();
  const loadData = useCallback(async () => {
    const isCurrent = loadDataLatest();
    setLoading(true);
    setError(null);
    try {
      const [deptRes, teachRes, staffRes, desigRes, catRes] = await Promise.all([
        apiFetch<{ departments: ApiDepartment[] }>(`/teachers/departments?branch_id=${branchId}`),
        apiFetch<{ teachers: ApiTeacher[] }>(`/teachers?branch_id=${branchId}`),
        apiFetch<{ staffMembers: ApiNonTeaching[] }>(`/staff?branch_id=${branchId}`),
        apiFetch<{ designations: string[] }>('/teachers/designations').catch(() => ({ designations: ['Faculty', 'Senior Faculty', 'HOD'] })),
        apiFetch<{ categories: string[] }>('/staff/categories').catch(() => ({ categories: ['Floor In Charge', 'Cleaning', 'Bus', 'Warden', 'Mess'] })),
      ]);
      if (!isCurrent()) return;
      setDepartments(deptRes.departments || []);
      setTeachers(teachRes.teachers || []);
      setNonTeaching(staffRes.staffMembers || []);
      if (desigRes.designations?.length) setDesignations(desigRes.designations);
      if (catRes.categories?.length) setCategories(catRes.categories);
    } catch (e: any) {
      if (isCurrent()) setError(e?.message || 'Failed to load staff records.');
    } finally {
      if (isCurrent()) setLoading(false);
    }
  }, [branchId, loadDataLatest]);

  useEffect(() => {
    loadData();
  }, [loadData]);

  const lockedDeptObj = useMemo(() => {
    // The server sends a HOD only their own department, so that wins over the name passed in.
    if (user?.role === 'HOD' && departments.length === 1) {
      return departments[0];
    }
    if (lockDept) {
      return departments.find((d) => d.name.toLowerCase() === lockDept.toLowerCase() || d.id === lockDept) || null;
    }
    return null;
  }, [lockDept, departments, user?.role]);

  const setNav = (n: Nav) => {
    if (lockedDeptObj && n.v === 'home') {
      setNavRaw({ v: 'dept', deptId: lockedDeptObj.id });
    } else {
      setNavRaw(n);
    }
  };

  const nav: Nav = useMemo(() => {
    if (lockedDeptObj && (navRaw.v === 'home' || (navRaw.v === 'dept' && navRaw.deptId !== lockedDeptObj.id))) {
      return { v: 'dept', deptId: lockedDeptObj.id };
    }
    return navRaw;
  }, [lockedDeptObj, navRaw]);

  const allRecords = useMemo<StaffRecord[]>(() => {
    const tList: StaffRecord[] = teachers.map((t) => ({
      kind: 'teaching',
      id: t.id,
      deptId: t.department_id || 'unassigned',
      deptName: t.department_name || 'General',
      name: t.name,
      designation: t.designation || 'Faculty',
      isHod: !!t.is_hod,
      status: dayCode(t.attendance_status),
      raw: t,
    }));
    const nList: StaffRecord[] = nonTeaching.map((s) => ({
      kind: 'non-teaching',
      id: s.id,
      deptId: s.department_id || NON_TEACHING_DEPT_ID,
      deptName: s.department_name || 'Administration & Support',
      name: s.name,
      designation: s.staff_category || s.role.replace(/_/g, ' '),
      isHod: false,
      status: dayCode(s.attendance_status),
      raw: s,
    }));
    return [...tList, ...nList];
  }, [teachers, nonTeaching]);

  useEffect(() => {
    if (open && allRecords.length > 0 && nav.v !== 'staff') {
      const found = allRecords.find((r) => r.id === open);
      if (found) setNavRaw({ v: 'staff', kind: found.kind, id: found.id });
    }
  }, [open, allRecords, nav.v, setNavRaw]);

  const deptGroups = useMemo(() => {
    const groups = departments.map((d) => {
      const list = allRecords.filter((r) => r.deptId === d.id);
      const hod = list.find((r) => r.isHod || (d.hod_user_id && r.kind === 'teaching' && r.raw.user_id === d.hod_user_id)) || null;
      const present = list.filter((r) => r.status === 'P').length;
      return {
        id: d.id,
        name: d.name,
        hod,
        hodName: hod?.name || d.hod_name || null,
        hasHod: !!hod || !!d.hod_user_id,
        teaching: list.filter((r): boolean => r.kind === 'teaching' && r.id !== hod?.id),
        nonTeaching: list.filter((r): boolean => r.kind === 'non-teaching'),
        list,
        presentPct: pct(present, list.length),
        marked: list.filter((r) => r.status !== 'N').length,
      };
    });
    const ntList = allRecords.filter((r) => r.deptId === NON_TEACHING_DEPT_ID);
    if (!lockedDeptObj && ntList.length > 0) {
      const present = ntList.filter((r) => r.status === 'P').length;
      groups.push({
        id: NON_TEACHING_DEPT_ID,
        name: 'Administration',
        hod: null,
        hodName: null,
        hasHod: true,
        teaching: [],
        nonTeaching: ntList,
        list: ntList,
        presentPct: pct(present, ntList.length),
        marked: ntList.filter((r) => r.status !== 'N').length,
      });
    }
    return groups;
  }, [departments, allRecords, lockedDeptObj]);

  const toPersonRows = (list: StaffRecord[]): PersonRow[] =>
    list.map((r) => ({
      id: r.id,
      name: r.name,
      sub: `${r.deptName} · ${r.designation}`,
      status: r.status === 'N' ? undefined : r.status,
      photo: photoOf(r),
    }));

  const addingDept = adding ? departments.find((d) => d.id === adding.deptId) : undefined;
  const addModal = adding && addingDept ? (
    <AddRealStaffModal
      kind={adding.kind}
      department={addingDept}
      designations={designations.filter((d) => d !== HOD_DESIGNATION)}
      categories={categories}
      onClose={() => setAdding(null)}
      onAdded={loadData}
    />
  ) : null;

  if (loading) {
    return (
      <div className="space-y-6 max-w-7xl mx-auto">
        <PageHead title="Staffs" sub="Loading staff records…" onBack={onExit} />
        <Card><p className="text-sm text-slate-500 py-8 text-center">Loading departments and staff…</p></Card>
      </div>
    );
  }

  if (error) {
    return (
      <div className="space-y-6 max-w-7xl mx-auto">
        <PageHead title="Staffs" sub="Could not load staff records" onBack={onExit} />
        <Card>
          <div className="py-8 text-center space-y-3">
            <p className="text-sm text-red-700 font-semibold">{error}</p>
            <button onClick={loadData} className="inline-flex items-center gap-2 px-4 py-2 rounded-xl bg-[#a3161b] text-white text-xs font-bold hover:bg-[#8f1218]">
              <RefreshCw className="w-3.5 h-3.5" /> Try again
            </button>
          </div>
        </Card>
      </div>
    );
  }

  if (nav.v === 'home') {
    const presentCount = allRecords.filter((r) => r.status === 'P').length;
    const absentCount = allRecords.filter((r) => r.status === 'A').length;
    const presentPct = pct(presentCount, allRecords.length);
    const show = (title: string, initial: 'P' | 'A' | 'L' | 'all') =>
      setPop({ title, rows: toPersonRows(allRecords), initial });

    return (
      <div className="space-y-6 max-w-7xl mx-auto">
        {pop && (
          <PeopleModal
            title={pop.title}
            rows={pop.rows}
            initial={pop.initial}
            onClose={() => setPop(null)}
            onOpen={(id) => {
              setPop(null);
              const found = allRecords.find((r) => r.id === id);
              if (found) setNav({ v: 'staff', kind: found.kind, id: found.id });
            }}
          />
        )}
        <PageHead
          title="Staffs"
          sub={`${currentBranch?.name || 'Campus'} · ${allRecords.length} staff across ${deptGroups.length} departments`}
          onBack={onExit}
        />
        <div className="grid grid-cols-2 lg:grid-cols-3 gap-3">
          <StatCard label="Total staff" value={allRecords.length} tone="slate" onClick={() => show('All staff · today', 'all')} />
          <StatCard label="Present today" value={presentCount} suffix={`${presentPct}% of staff`} tone="green" onClick={() => show('Present today', 'P')} />
          <StatCard label="Absent" value={absentCount} onClick={() => show('Absent today', 'A')} />
        </div>
        {deptGroups.length === 0 ? (
          <Empty text="No departments or staff found for this branch." />
        ) : (
          <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-5 gap-4">
            {deptGroups.map((d) => (
              <button key={d.id} onClick={() => setNav({ v: 'dept', deptId: d.id })} className="mt-tile mt-tile-card text-left rounded-2xl bg-white p-4 flex flex-col gap-3">
                <SubjectIcon subject={d.name} className="w-16 h-16" />
                <div className="min-w-0 w-full">
                  <p className="text-sm font-bold text-slate-900 font-heading truncate">{d.name}</p>
                  {d.id !== NON_TEACHING_DEPT_ID && (
                    <p className="text-[11px] text-slate-500 truncate">HOD: {d.hodName ?? 'Not assigned'}</p>
                  )}
                  <p className="text-[11px] text-slate-500">
                    {d.id === NON_TEACHING_DEPT_ID ? `${d.nonTeaching.length} non-teaching` : `${d.list.length - d.nonTeaching.length} teaching · ${d.nonTeaching.length} non-teaching`}
                  </p>
                </div>
                <div className="w-full">
                  <div className="flex justify-between text-[10px] text-slate-500 mb-1">
                    <span>Today</span>
                    <b className="text-slate-800">{d.marked === 0 ? 'Not marked' : `${d.presentPct}%`}</b>
                  </div>
                  <Bar value={d.marked === 0 ? 0 : d.presentPct} color={GREEN} h="h-1.5" />
                </div>
              </button>
            ))}
          </div>
        )}
      </div>
    );
  }

  if (nav.v === 'dept') {
    const group = deptGroups.find((g) => g.id === nav.deptId) || deptGroups[0];
    if (!group) {
      return (
        <div className="space-y-5 max-w-7xl mx-auto">
          <PageHead title="Staffs" onBack={onExit} />
          <Empty text="No staff records in this department." />
        </div>
      );
    }
    const tab = nav.tab || 'Faculty';
    const crumbs = [{ label: 'Staffs', onClick: () => setNav({ v: 'home' }) }, { label: group.name }];

    return (
      <div className="space-y-5 max-w-7xl mx-auto">
        <PageHead
          title={group.name}
          sub={`${group.list.length} staff`}
          onBack={() => (lockedDeptObj ? onExit() : setNav({ v: 'home' }))}
          crumbs={lockedDeptObj ? [{ label: group.name }] : crumbs}
          right={
            <SubjectIcon subject={group.name} className="w-11 h-11" />
          }
        />
        {addModal}
        <TabBar items={['Faculty', 'Attendance']} value={tab} onChange={(t) => setNav({ v: 'dept', deptId: group.id, tab: t })} />
        {tab === 'Faculty' ? (
          <div className="space-y-6">
            {group.id !== NON_TEACHING_DEPT_ID && (
              <StaffSection
                title="Head of department"
                action={isAdminOrPrincipal && !group.hasHod ? { label: '+ Add HOD', onClick: () => setAdding({ kind: 'hod', deptId: group.id }) } : undefined}
              >
                {group.hod ? (
                  <button onClick={() => setNav({ v: 'staff', kind: group.hod!.kind, id: group.hod!.id })} className="mt-tile-card w-full sm:w-auto sm:min-w-[360px] text-left rounded-2xl bg-[#8f1218] text-white p-4 flex items-center gap-4">
                    <Avatar name={group.hod.name} src={photoOf(group.hod)} size={64} />
                    <span>
                      <b className="block text-base font-heading">{group.hod.name}</b>
                      <span className="text-xs text-white/75">{group.hod.designation}</span>
                      {group.hod.kind === 'teaching' && (
                        <span className="block text-xs text-white/75 mt-0.5">
                          {group.hod.raw.qualification || 'Faculty'} · {group.hod.raw.experience_years || 0} yrs
                        </span>
                      )}
                      {!photoOf(group.hod) && isAdminOrPrincipal && <span className="block text-xs text-white font-semibold underline mt-1">Add photo</span>}
                    </span>
                  </button>
                ) : group.hasHod ? (
                  <p className="text-sm font-semibold text-slate-900">{group.hodName || 'Assigned'}</p>
                ) : (
                  <p className="text-xs text-slate-500">
                    No HOD assigned yet.{isAdminOrPrincipal ? ' Add the HOD first. After that you can add teaching and non-teaching staff.' : ''}
                  </p>
                )}
              </StaffSection>
            )}
            {group.id !== NON_TEACHING_DEPT_ID && (group.hasHod || group.teaching.length > 0) && (
              <StaffSection
                title="Teaching staff"
                count={group.teaching.length}
                action={canManage && group.hasHod ? { label: '+ Add staff', onClick: () => setAdding({ kind: 'teaching', deptId: group.id }) } : undefined}
              >
                <StaffGrid list={group.teaching} empty="No teaching staff added yet." onOpen={(r) => setNav({ v: 'staff', kind: r.kind, id: r.id })} />
              </StaffSection>
            )}
            {(group.hasHod || group.nonTeaching.length > 0) && (
              <StaffSection
                title="Non-teaching staff"
                count={group.nonTeaching.length}
                action={isAdminOrPrincipal && group.hasHod && group.id !== NON_TEACHING_DEPT_ID ? { label: '+ Add staff', onClick: () => setAdding({ kind: 'non-teaching', deptId: group.id }) } : undefined}
              >
                <StaffGrid list={group.nonTeaching} empty="No non-teaching staff added yet." onOpen={(r) => setNav({ v: 'staff', kind: r.kind, id: r.id })} />
              </StaffSection>
            )}
          </div>
        ) : (
          <RealDeptAttendance
            list={group.list}
            canMark={canManage}
            onMarkNonTeaching={async (id, status) => {
              try {
                await apiFetch(`/staff/${id}/attendance`, { method: 'POST', body: JSON.stringify({ status }) });
                showToast(`Marked ${status.toLowerCase()}.`, 'success');
                loadData();
              } catch (e: any) {
                showToast(e?.message || 'Failed to mark attendance.', 'error');
              }
            }}
            onOpen={(r) => setNav({ v: 'staff', kind: r.kind, id: r.id, tab: 'Attendance' })}
          />
        )}
      </div>
    );
  }

  const record = allRecords.find((r) => r.id === nav.id && r.kind === nav.kind) || allRecords.find((r) => r.id === nav.id);
  if (!record) {
    return (
      <div className="space-y-5 max-w-7xl mx-auto">
        <PageHead title="Staff not found" onBack={() => setNav({ v: 'home' })} />
        <Empty text="This staff member was not found." />
      </div>
    );
  }

  const back = () => {
    if (via && hasReturn()) {
      setVia(false);
      returnBack();
    } else {
      setNav({ v: 'dept', deptId: record.deptId });
    }
  };

  return (
    <div className="space-y-5 max-w-7xl mx-auto">
      <PageHead
        title={record.name}
        sub={record.designation}
        onBack={back}
        crumbs={[
          { label: 'Staffs', onClick: () => setNav({ v: 'home' }) },
          { label: record.deptName, onClick: back },
          { label: record.name },
        ]}
      />
      <RealStaffDetail
        record={record}
        tab={nav.tab || 'Account'}
        setTab={(t) => setNav({ v: 'staff', kind: record.kind, id: record.id, tab: t })}
        canEdit={record.kind === 'teaching' ? canManage : isAdminOrPrincipal}
        canResetPassword={user?.role === 'ADMIN' && record.kind === 'teaching'}
        onUpdated={loadData}
      />
    </div>
  );
};

const StaffSection: React.FC<{
  title: string;
  count?: number;
  action?: { label: string; onClick: () => void };
  children: React.ReactNode;
}> = ({ title, count, action, children }) => (
  <section className="rounded-2xl border border-[#ece4da] bg-white p-4">
    <div className="flex items-center justify-between gap-3 mb-3 min-h-9">
      <h3 className="text-sm font-bold font-heading text-slate-900">
        {title} {count !== undefined && <span className="text-slate-500 font-medium">({count})</span>}
      </h3>
      {action && (
        <button onClick={action.onClick} className="shrink-0 px-3.5 py-2 rounded-xl bg-[#a3161b] text-white text-xs font-semibold hover:bg-[#8f1218] transition">
          {action.label}
        </button>
      )}
    </div>
    {children}
  </section>
);

const StaffGrid: React.FC<{ list: StaffRecord[]; empty: string; onOpen: (r: StaffRecord) => void }> = ({ list, empty, onOpen }) =>
  list.length === 0 ? (
    <p className="text-xs text-slate-500">{empty}</p>
  ) : (
    <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-3">
      {list.map((s) => (
        <button key={s.id} onClick={() => onOpen(s)} className="mt-tile-card text-left rounded-2xl border border-[#ece4da] bg-white p-3 flex items-center gap-3 hover:border-[#d9a85a] transition">
          <Avatar name={s.name} src={photoOf(s)} size={46} />
          <span className="min-w-0 flex-1">
            <b className="block text-sm text-slate-900 truncate">{s.name}</b>
            <span className="block text-[11px] text-slate-500 truncate">{s.designation}</span>
          </span>
          <TodayPill status={s.status} />
        </button>
      ))}
    </div>
  );

const RealDeptAttendance: React.FC<{
  list: StaffRecord[];
  canMark: boolean;
  onMarkNonTeaching: (id: string, status: 'PRESENT' | 'ABSENT') => void;
  onOpen: (r: StaffRecord) => void;
}> = ({ list, canMark, onMarkNonTeaching, onOpen }) => {
  const present = list.filter((s) => s.status === 'P').length;
  const absent = list.filter((s) => s.status === 'A').length;
  const pPct = pct(present, list.length);
  return (
    <div className="space-y-5">
      <div className="grid grid-cols-3 gap-3">
        <StatCard label="Present today" value={pPct} suffix="% present" tone="green" />
        <StatCard label="Present" value={present} suffix="staff today" tone="slate" />
        <StatCard label="Absent" value={absent} />
      </div>
      <Card title="Staff-wise attendance (Today)">
        <div className="overflow-x-auto">
          <table className="w-full text-sm">
            <thead>
              <tr className="text-left text-xs text-slate-500 border-b border-[#f0ebe4]">
                <th className="py-2 pr-3">Staff</th>
                <th className="pr-3">Status</th>
                {canMark && <th className="pr-3">Mark</th>}
                <th className="text-right">Details</th>
              </tr>
            </thead>
            <tbody>
              {list.map((s) => (
                <tr key={s.id} className="border-b border-[#f7f2ec]">
                  <td className="py-2.5 pr-3">
                    <span className="inline-flex items-center gap-2">
                      <Avatar name={s.name} src={photoOf(s)} size={30} />
                      <span>
                        <b className="block text-slate-900 text-[13px]">{s.name}</b>
                        <span className="text-[11px] text-slate-500">{s.designation}</span>
                      </span>
                    </span>
                  </td>
                  <td className="pr-3">
                    <TodayPill status={s.status} />
                  </td>
                  {canMark && (
                    <td className="pr-3">
                      {s.kind === 'non-teaching' ? (
                        <div className="inline-flex gap-1.5">
                          <button onClick={() => onMarkNonTeaching(s.id, 'PRESENT')} className="px-2 py-1 rounded-lg bg-emerald-50 text-emerald-700 text-xs font-semibold hover:bg-emerald-100">Present</button>
                          <button onClick={() => onMarkNonTeaching(s.id, 'ABSENT')} className="px-2 py-1 rounded-lg bg-rose-50 text-rose-700 text-xs font-semibold hover:bg-rose-100">Absent</button>
                        </div>
                      ) : (
                        <span className="text-xs text-slate-400">Via substitution</span>
                      )}
                    </td>
                  )}
                  <td className="text-right">
                    <button onClick={() => onOpen(s)} className="p-2 rounded-lg border border-[#ded9cf] text-slate-600 hover:text-[#a3161b] hover:border-[#d9a85a]" title="View details">
                      <Eye className="w-4 h-4" />
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Card>
    </div>
  );
};

const RealStaffDetail: React.FC<{
  record: StaffRecord;
  tab: string;
  setTab: (t: string) => void;
  canEdit: boolean;
  canResetPassword?: boolean;
  onUpdated: () => void;
}> = ({ record, tab, setTab, canEdit, canResetPassword, onUpdated }) => {
  const [timetable, setTimetable] = useState<ApiTimetableSlot[]>([]);
  const [ttLoading, setTtLoading] = useState(false);

  useEffect(() => {
    if (record.kind === 'teaching' && tab === 'Timetable') {
      setTtLoading(true);
      apiFetch<{ timetable: ApiTimetableSlot[] }>(`/teachers/${record.id}`)
        .then((r) => setTimetable(r.timetable || []))
        .catch(() => setTimetable([]))
        .finally(() => setTtLoading(false));
    }
  }, [record.kind, record.id, tab]);

  const handleSave = async (vals: Record<string, string>) => {
    try {
      if (record.kind === 'teaching') {
        await apiFetch(`/teachers/${record.id}`, {
          method: 'PUT',
          body: JSON.stringify({
            name: vals.name,
            phone: vals.mobile,
            designation: vals.designation,
            qualification: vals.qualification,
            specialization: vals.specialization,
            experience_years: parseInt(vals.experience, 10) || 0,
          }),
        });
      } else {
        await apiFetch(`/staff/${record.id}`, {
          method: 'PUT',
          body: JSON.stringify({
            name: vals.name,
            phone: vals.mobile,
            staff_category: vals.category,
          }),
        });
      }
      showToast('Staff details updated.', 'success');
      onUpdated();
    } catch (e: any) {
      showToast(e?.message || 'Could not update staff details.', 'error');
    }
  };

  const fields =
    record.kind === 'teaching'
      ? [
          { key: 'name', label: 'Name', value: record.raw.name || '', locked: !canEdit },
          { key: 'dept', label: 'Department', value: record.raw.department_name || '-', locked: true },
          { key: 'designation', label: 'Designation', value: record.raw.designation || '', locked: !canEdit },
          { key: 'mobile', label: 'Mobile', value: record.raw.phone || '', locked: !canEdit },
          { key: 'email', label: 'Email', value: record.raw.email || '-', locked: true },
          { key: 'empId', label: 'Employee ID', value: record.raw.employee_id || '-', locked: true },
          { key: 'qualification', label: 'Qualification', value: record.raw.qualification || '', locked: !canEdit },
          { key: 'specialization', label: 'Specialization', value: record.raw.specialization || '', locked: !canEdit },
          { key: 'experience', label: 'Experience (years)', value: String(record.raw.experience_years || 0), locked: !canEdit },
        ]
      : [
          { key: 'name', label: 'Name', value: record.raw.name || '', locked: !canEdit },
          { key: 'role', label: 'Role', value: record.raw.role.replace(/_/g, ' '), locked: true },
          { key: 'category', label: 'Category', value: record.raw.staff_category || '', locked: !canEdit },
          { key: 'mobile', label: 'Mobile', value: record.raw.phone || '', locked: !canEdit },
          { key: 'email', label: 'Email', value: record.raw.email || '-', locked: true },
          { key: 'username', label: 'Username', value: record.raw.username || '-', locked: true },
        ];

  return (
    <div className="space-y-5">
      <div className="rounded-3xl bg-[#8f1218] text-white p-5 flex items-center gap-4">
        <PhotoBox
          name={record.name}
          src={photoOf(record)}
          uploadTo={canEdit ? `/${record.kind === 'teaching' ? 'teachers' : 'staff'}/${record.id}/photo` : undefined}
          onUploaded={onUpdated}
        />
        <div className="min-w-0 flex-1">
          <h2 className="text-xl font-bold font-heading">{record.name}</h2>
          <p className="text-sm text-white/80">{record.designation}</p>
          <p className="text-xs text-white/65 mt-1">
            {record.kind === 'teaching' ? record.raw.employee_id : record.raw.username}
            {(record.kind === 'teaching' ? record.raw.phone : record.raw.phone) ? ` · ${record.kind === 'teaching' ? record.raw.phone : record.raw.phone}` : ''}
          </p>
        </div>
        {canResetPassword && record.kind === 'teaching' && (
          <div className="self-start">
            <ResetPasswordButton endpoint={`/teachers/${record.id}/password`} name={record.name} loginId={record.raw.employee_id} />
          </div>
        )}
      </div>
      <TabBar
        items={record.kind === 'non-teaching' ? ['Account', 'Attendance'] : ['Account', 'Attendance', 'Timetable']}
        value={tab}
        onChange={setTab}
      />
      {tab === 'Account' && (
        <EditableCard id={record.id} title="Account details" fields={fields} onSaved={canEdit ? handleSave : undefined} />
      )}
      {tab === 'Attendance' && (
        <Card title="Today's attendance">
          <div className="flex items-center gap-4">
            <TodayPill status={record.status} />
            <span className="text-sm text-slate-600">{record.status === 'N' ? 'Not marked yet today' : 'Recorded for today'}</span>
          </div>
        </Card>
      )}
      {tab === 'Timetable' && record.kind === 'teaching' && (
        <Card title="Weekly timetable" right={<Pill tone="gold">{timetable.length} periods / week</Pill>}>
          {ttLoading ? (
            <p className="text-xs text-slate-500 py-4">Loading timetable…</p>
          ) : timetable.length === 0 ? (
            <Empty text="No timetable periods assigned yet." />
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full text-xs">
                <thead>
                  <tr className="text-left text-slate-500 border-b border-[#f0ebe4]">
                    <th className="py-2 pr-3">Day</th>
                    <th className="pr-3">Time</th>
                    <th className="pr-3">Subject</th>
                    <th className="pr-3">Class</th>
                    <th>Room</th>
                  </tr>
                </thead>
                <tbody>
                  {timetable.map((slot) => (
                    <tr key={slot.id} className="border-b border-[#f7f2ec]">
                      <td className="py-2 pr-3 font-semibold text-slate-800">{slot.day_of_week}</td>
                      <td className="pr-3 text-slate-600">{slot.start_time} – {slot.end_time}</td>
                      <td className="pr-3 font-medium text-slate-900">{slot.subject_name}</td>
                      <td className="pr-3 text-slate-700">{slot.class_name} - {slot.section_name}</td>
                      <td className="text-slate-600">{slot.room_number}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </Card>
      )}
    </div>
  );
};

const ADD_TITLE: Record<AddKind, string> = { hod: 'Add HOD', teaching: 'Add teaching staff', 'non-teaching': 'Add non-teaching staff' };

const AddRealStaffModal: React.FC<{
  kind: AddKind;
  department: ApiDepartment;
  designations: string[];
  categories: string[];
  onClose: () => void;
  onAdded: () => void;
}> = ({ kind, department, designations, categories, onClose, onAdded }) => {
  const [name, setName] = useState('');
  const [employeeId, setEmployeeId] = useState('');
  const [designation, setDesignation] = useState(designations.includes('Faculty') ? 'Faculty' : designations[0] || 'Faculty');
  const [category, setCategory] = useState(categories[0] || 'Floor In Charge');
  const [phone, setPhone] = useState('');
  const [email, setEmail] = useState('');
  const [qualification, setQualification] = useState('');
  const [experience, setExperience] = useState('0');
  const [photo, setPhoto] = useState<File | null>(null);
  const [err, setErr] = useState('');
  const [busy, setBusy] = useState(false);
  const [login, setLogin] = useState<{ username: string; password: string } | null>(null);

  const inp = 'w-full px-3 py-2 rounded-xl border border-[#ded9cf] bg-white text-sm text-slate-900 outline-none focus:border-[#a3161b]';

  const finish = () => {
    onClose();
    onAdded();
  };

  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!name.trim()) return setErr('Enter the name.');
    if (kind !== 'non-teaching' && !employeeId.trim()) return setErr('Enter the employee ID.');
    setBusy(true);
    setErr('');
    const common = { name: name.trim(), department_id: department.id, phone: phone.trim(), email: email.trim() || undefined };
    try {
      const res = kind === 'non-teaching'
        ? await apiFetch<any>('/staff', { method: 'POST', body: JSON.stringify({ ...common, staff_category: category }) })
        : await apiFetch<any>('/teachers', {
            method: 'POST',
            body: JSON.stringify({
              ...common,
              employee_id: employeeId.trim(),
              ...(kind === 'hod' ? { is_hod: true } : { designation }),
              qualification: qualification.trim(),
              experience_years: Number(experience) || 0,
            }),
          });
      showToast(kind === 'hod' ? 'HOD added.' : 'Staff added.', 'success');
      if (photo) {
        // The person is already saved, so a photo problem must not look like a failed add.
        await uploadPhoto(kind === 'non-teaching' ? `/staff/${res.staffId}/photo` : `/teachers/${res.teacherId}/photo`, photo)
          .catch(() => showToast('The photo was not saved. Open their profile to add it.', 'error'));
      }
      // The password is shown only once, so it stays on screen until it is closed.
      if (res.temporaryPassword) setLogin({ username: res.username, password: res.temporaryPassword });
      else finish();
    } catch (e: any) {
      setErr(e?.message || 'Could not add this person.');
    } finally {
      setBusy(false);
    }
  };

  if (login) {
    return (
      <div className="fixed inset-0 z-[70] bg-slate-900/50 flex items-center justify-center p-4">
        <div role="dialog" aria-label="Login details" className="bg-white rounded-3xl shadow-2xl w-full max-w-sm p-5 space-y-4">
          <h3 className="text-base font-bold font-heading text-slate-900">{name.trim()} added</h3>
          <p className="text-xs text-slate-600">Write down this login and give it to them. The password is not shown again.</p>
          <dl className="rounded-2xl bg-slate-50 border border-slate-200 p-3 text-sm space-y-2">
            <div>
              <dt className="text-xs text-slate-500">Username</dt>
              <dd className="font-semibold text-slate-900 break-all select-all">{login.username}</dd>
            </div>
            <div>
              <dt className="text-xs text-slate-500">Password</dt>
              <dd className="font-semibold text-slate-900 break-all select-all">{login.password}</dd>
            </div>
          </dl>
          <button onClick={finish} className="w-full px-4 py-2 rounded-xl bg-[#a3161b] text-white text-sm font-semibold hover:bg-[#8f1218]">Done</button>
        </div>
      </div>
    );
  }

  return (
    <div className="fixed inset-0 z-[70] bg-slate-900/50 flex items-center justify-center p-4" onClick={onClose}>
      <form onClick={(e) => e.stopPropagation()} onSubmit={submit} className="bg-white rounded-3xl shadow-2xl w-full max-w-xl max-h-[90vh] flex flex-col">
        <div className="flex items-center justify-between px-5 py-4 border-b border-[#f0ebe4]">
          <div>
            <h3 className="text-base font-bold font-heading text-slate-900">{ADD_TITLE[kind]}</h3>
            <p className="text-xs text-slate-500">{department.name}</p>
          </div>
          <button type="button" onClick={onClose} aria-label="Close" className="p-1.5 rounded-lg text-slate-500 hover:bg-slate-100"><X className="w-4 h-4" /></button>
        </div>
        <div className="p-5 overflow-y-auto grid grid-cols-1 sm:grid-cols-2 gap-3">
          <label className="block sm:col-span-2">
            <span className="block text-xs font-semibold text-slate-600 mb-1">Full name *</span>
            <input className={inp} value={name} onChange={(e) => setName(e.target.value)} autoFocus placeholder="e.g. Mrs. Kavya R" />
          </label>
          {kind === 'non-teaching' ? (
            <label className="block sm:col-span-2">
              <span className="block text-xs font-semibold text-slate-600 mb-1">Work type *</span>
              <select className={inp} value={category} onChange={(e) => setCategory(e.target.value)}>
                {categories.map((c) => <option key={c} value={c}>{c}</option>)}
              </select>
            </label>
          ) : (
            <>
              <label className="block">
                <span className="block text-xs font-semibold text-slate-600 mb-1">Employee ID *</span>
                <input className={inp} value={employeeId} onChange={(e) => setEmployeeId(e.target.value)} placeholder="e.g. EMP-101" />
              </label>
              {kind === 'teaching' && (
                <label className="block">
                  <span className="block text-xs font-semibold text-slate-600 mb-1">Designation</span>
                  <select className={inp} value={designation} onChange={(e) => setDesignation(e.target.value)}>
                    {designations.map((d) => <option key={d} value={d}>{d}</option>)}
                  </select>
                </label>
              )}
              <label className="block">
                <span className="block text-xs font-semibold text-slate-600 mb-1">Qualification</span>
                <input className={inp} value={qualification} onChange={(e) => setQualification(e.target.value)} placeholder="M.Sc, B.Ed" />
              </label>
              <label className="block">
                <span className="block text-xs font-semibold text-slate-600 mb-1">Experience (years)</span>
                <input className={inp} type="number" min={0} value={experience} onChange={(e) => setExperience(e.target.value)} />
              </label>
            </>
          )}
          <label className="block">
            <span className="block text-xs font-semibold text-slate-600 mb-1">Mobile</span>
            <input className={inp} inputMode="tel" value={phone} onChange={(e) => setPhone(e.target.value)} />
          </label>
          <label className="block">
            <span className="block text-xs font-semibold text-slate-600 mb-1">Email</span>
            <input className={inp} type="email" value={email} onChange={(e) => setEmail(e.target.value)} />
          </label>
          <label className="block sm:col-span-2">
            <span className="block text-xs font-semibold text-slate-600 mb-1">Photo (you can also add it later)</span>
            <input className={inp} type="file" accept="image/jpeg,image/png,image/webp" onChange={(e) => setPhoto(e.target.files?.[0] || null)} />
          </label>
        </div>
        <div className="px-5 py-4 border-t border-[#f0ebe4] flex items-center justify-between gap-3">
          <p className="text-xs text-red-600 min-h-4">{err}</p>
          <div className="flex gap-2">
            <button type="button" onClick={onClose} className="px-4 py-2 rounded-xl border border-[#ded9cf] text-sm font-semibold text-slate-700">Cancel</button>
            <button type="submit" disabled={busy} className="px-4 py-2 rounded-xl bg-[#a3161b] disabled:opacity-60 text-white text-sm font-semibold hover:bg-[#8f1218]">
              {busy ? 'Saving…' : kind === 'hod' ? 'Add HOD' : 'Add staff'}
            </button>
          </div>
        </div>
      </form>
    </div>
  );
};

// Kept for AttendanceAcademic compatibility
const staffRows = (list: Staff[]): PersonRow[] => {
  const d = new Date();
  return list.map((s) => {
    const st = staffStatus(s.id, d);
    return { id: s.id, name: s.name, sub: `${s.role === 'Non-Teaching' ? s.designation : s.subject + ' · ' + s.role}`, status: st === 'H' ? undefined : st, note: st === 'P' ? checkIn(s.id) : undefined };
  });
};

const todayCounts = (list: Staff[]) => {
  const d = new Date();
  let p = 0, a = 0, l = 0;
  list.forEach((s) => { const st = staffStatus(s.id, d); if (st === 'P') p++; else if (st === 'A') a++; else if (st === 'L') l++; });
  return { p, a, l, pct: pct(p, p + a + l) };
};

const StatusPill: React.FC<{ st: Status }> = ({ st }) => (
  <Pill tone={st === 'P' ? 'green' : st === 'A' ? 'red' : st === 'L' ? 'amber' : 'grey'}>
    {st === 'P' ? 'Present' : st === 'A' ? 'Absent' : st === 'L' ? 'Leave' : 'Not marked'}
  </Pill>
);

const PeriodSwitch: React.FC<{ value: Period; onChange: (p: Period) => void }> = ({ value, onChange }) => (
  <div className="flex gap-2">{PERIODS.map((p) => <Chip key={p.key} active={value === p.key} onClick={() => onChange(p.key)}>{p.label}</Chip>)}</div>
);

export const DeptAttendance: React.FC<{ list: Staff[]; onOpen?: (id: string) => void }> = ({ list, onOpen }) => {
  const [period, setPeriod] = useState<Period>('week');
  const series = useMemo(() => attendanceSeries(list, period), [list, period]);
  const sum = series.reduce((a, b) => ({ p: a.p + b.present, a: a.a + b.absent, l: a.l + b.leave }), { p: 0, a: 0, l: 0 });
  const today = todayCounts(list);
  const rows = list.map((s) => ({ s, st: staffPeriodStats(s, period) }));
  const [pop, setPop] = useState<'P' | 'A' | 'L' | 'all' | null>(null);
  const popRows: PersonRow[] = pop
    ? (period === 'day'
        ? staffRows(list)
        : rows
            .map(({ s, st }) => ({
              id: s.id,
              name: s.name,
              sub: s.role === 'Non-Teaching' ? s.designation : s.subject,
              status: pop === 'all' ? undefined : pop,
              note: pop === 'all' ? `${st.percent}%` : `${pop === 'P' ? st.present : pop === 'A' ? st.absent : st.leave} days`,
            }))
            .filter((r) => pop === 'all' || parseInt(r.note || '0', 10) > 0))
    : [];
  void dayName;
  void GREY;
  return (
    <div className="space-y-5">
      {pop && (
        <PeopleModal
          title={`${pop === 'P' ? 'Present' : pop === 'A' ? 'Absent' : pop === 'L' ? 'On leave' : 'All staff'} · ${period === 'day' ? 'today' : 'this ' + period}`}
          rows={popRows}
          initial={period === 'day' ? pop : 'all'}
          onClose={() => setPop(null)}
          onOpen={onOpen ? (id) => { setPop(null); onOpen(id); } : (id) => { setPop(null); gotoDetail('staff', id); }}
        />
      )}
      <PeriodSwitch value={period} onChange={setPeriod} />
      <div className="grid grid-cols-2 lg:grid-cols-4 gap-3">
        <StatCard label={period === 'day' ? 'Present today' : 'Average attendance'} value={period === 'day' ? today.pct : pct(sum.p, sum.p + sum.a + sum.l)} suffix="% present" tone="green" onClick={() => setPop('all')} />
        <StatCard label="Present" value={period === 'day' ? today.p : sum.p} suffix={period === 'day' ? 'staff today' : 'staff-days'} tone="slate" onClick={() => setPop('P')} />
        <StatCard label="Leave" value={period === 'day' ? today.l : sum.l} tone="gold" onClick={() => setPop('L')} />
        <StatCard label="Absent" value={period === 'day' ? today.a : sum.a} onClick={() => setPop('A')} />
      </div>
      {period === 'day' ? (
        <Card title="Today">
          <Donut
            centre={`${today.pct}%`}
            centreSub="present"
            parts={[
              { label: 'Present', v: today.p, color: GREEN, onClick: () => setPop('P') },
              { label: 'Leave', v: today.l, color: AMBER, onClick: () => setPop('L') },
              { label: 'Absent', v: today.a, color: RED, onClick: () => setPop('A') },
            ]}
          />
        </Card>
      ) : (
        <Card title={period === 'week' ? 'Last 7 days' : period === 'month' ? 'Last 30 days' : 'Last 12 months'} right={<Legend items={[{ label: 'Present', color: GREEN }, { label: 'Leave', color: AMBER }, { label: 'Absent', color: RED }]} />}>
          <BarChart data={series.map((b) => ({ label: b.label, title: `${b.label}: ${b.present} present, ${b.leave} leave, ${b.absent} absent`, parts: [{ v: b.present, color: GREEN }, { v: b.leave, color: AMBER }, { v: b.absent, color: RED }] }))} />
        </Card>
      )}
      <Card title="Staff-wise attendance">
        <div className="overflow-x-auto">
          <table className="w-full text-sm">
            <thead>
              <tr className="text-left text-xs text-slate-500 border-b border-[#f0ebe4]">
                <th className="py-2 pr-3">Staff</th>
                {period === 'day' ? <><th className="pr-3">Status</th><th className="pr-3">Check-in</th></> : <><th className="pr-3">Present</th><th className="pr-3">Leave</th><th className="pr-3">Absent</th><th className="pr-3 w-36">Attendance</th></>}
                {onOpen && <th className="text-right">Details</th>}
              </tr>
            </thead>
            <tbody>
              {rows.map(({ s, st }) => {
                const td = staffStatus(s.id, new Date());
                return (
                  <tr key={s.id} className="border-b border-[#f7f2ec]">
                    <td className="py-2.5 pr-3">
                      <span className="inline-flex items-center gap-2">
                        <Avatar name={s.name} pid={s.id} size={30} />
                        <span><b className="block text-slate-900 text-[13px]">{s.name}</b><span className="text-[11px] text-slate-500">{s.role}</span></span>
                      </span>
                    </td>
                    {period === 'day' ? (
                      <><td className="pr-3"><StatusPill st={td} /></td><td className="pr-3 text-xs text-slate-600">{td === 'P' ? checkIn(s.id) : '-'}</td></>
                    ) : (
                      <>
                        <td className="pr-3 text-emerald-700 font-semibold">{st.present}</td>
                        <td className="pr-3 text-amber-600 font-semibold">{st.leave}</td>
                        <td className="pr-3 text-red-600 font-semibold">{st.absent}</td>
                        <td className="pr-3"><div className="flex items-center gap-2"><div className="flex-1"><Bar value={st.percent} color={st.percent >= 90 ? GREEN : st.percent >= 80 ? AMBER : RED} /></div><b className="text-xs w-9 text-right">{st.percent}%</b></div></td>
                      </>
                    )}
                    {onOpen && (
                      <td className="text-right">
                        <button onClick={() => onOpen(s.id)} className="p-2 rounded-lg border border-[#ded9cf] text-slate-600 hover:text-[#a3161b] hover:border-[#d9a85a]" title="View details">
                          <Eye className="w-4 h-4" />
                        </button>
                      </td>
                    )}
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      </Card>
    </div>
  );
};
