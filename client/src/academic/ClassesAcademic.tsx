import React, { useCallback, useEffect, useMemo, useState } from 'react';
import { RefreshCw, Settings2, X } from 'lucide-react';
import { useLatestRequest } from './latest';
import { apiFetch } from '../services/api';
import { useAuth } from '../context/AuthContext';
import { showToast } from '../utils/toast';
import { usePS } from './persist';
import { RealStudentProfileView } from './StudentsAcademic';
import {
  Avatar, Card, Chip, Empty, GroupIcon, PageHead, PickCard, Pill, StandardIcon, StatCard, TabBar,
} from './uiPeople';

interface ApiSection {
  id: string;
  class_id: string;
  name: string;
  default_batch_id: string | null;
  default_batch_name: string | null;
  room_id: string | null;
  room_number: string | null;
  room_floor: number | null;
  studentCount: number;
  class_teacher_id?: string | null;
  class_teacher_name?: string | null;
}

interface ApiClass {
  id: string;
  name: string;
  sections: ApiSection[];
  studentCount: number;
}

interface ApiRoom {
  id: string;
  room_number: string;
  floor: number;
}

interface ApiStudent {
  id: string;
  register_number: string;
  name: string;
  photo_url: string | null;
  is_active: number;
  batch_name: string;
  residence_status: string;
}

interface ApiTimetableEntry {
  id: string;
  day_of_week: string;
  period_number: number;
  start_time: string;
  end_time: string;
  subject_name: string;
  room_number: string;
  teacher_name?: string;
}
// A break between periods (lunch, washroom, tea…), as the timetable generator saved it.
interface ApiBreak { after_period: number; label: string; kind: string; start: string; end: string; saturday: boolean }

type Nav =
  | { v: 'home' }
  | { v: 'cls'; clsId: string }
  | { v: 'sec'; secId: string; tab?: string };

const stdIconId = (name: string) => (/2|ii/i.test(name) ? '12' : /long|lt/i.test(name) ? 'LT' : '11');

export const ClassesAcademic: React.FC<{ onExit: () => void; onManage?: () => void }> = ({ onExit, onManage }) => {
  const { user, currentBranch } = useAuth();
  const branchId = currentBranch?.id || '';
  const [nav, setNav] = usePS<Nav>('classes', 'nav', { v: 'home' });

  const [classes, setClasses] = useState<ApiClass[]>([]);
  const [rooms, setRooms] = useState<ApiRoom[]>([]);
  const [teacherSectionIds, setTeacherSectionIds] = useState<Set<string> | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [addModal, setAddModal] = useState<{ mode: 'class' | 'section'; classId?: string } | null>(null);

  const isTeacher = user?.role === 'TEACHER';
  const isAdminOrPrincipal = ['ADMIN', 'PRINCIPAL'].includes(user?.role || '');

  const loadDataLatest = useLatestRequest();
  const loadData = useCallback(async () => {
    const isCurrent = loadDataLatest();
    setLoading(true);
    setError(null);
    try {
      const [clsRes, roomRes] = await Promise.all([
        apiFetch<{ classes: ApiClass[] }>(`/classes?branch_id=${branchId}`),
        apiFetch<{ rooms: ApiRoom[] }>(`/classes/rooms?branch_id=${branchId}`).catch(() => ({ rooms: [] })),
      ]);
      if (!isCurrent()) return;
      setClasses(clsRes.classes || []);
      setRooms(roomRes.rooms || []);

      if (isTeacher) {
        const [meProf, meTt] = await Promise.all([
          apiFetch<{ assignments?: { section_id: string }[] }>('/teachers/me/profile').catch(() => ({ assignments: [] })),
          apiFetch<{ timetable?: { section_id: string }[] }>('/teachers/me/timetable').catch(() => ({ timetable: [] })),
        ]);
        if (!isCurrent()) return;
        const ids = new Set<string>();
        (meProf.assignments || []).forEach((a) => { if (a.section_id) ids.add(a.section_id); });
        (meTt.timetable || []).forEach((t) => { if (t.section_id) ids.add(t.section_id); });
        setTeacherSectionIds(ids);
      } else {
        setTeacherSectionIds(null);
      }
    } catch (e: any) {
      if (isCurrent()) setError(e?.message || 'Failed to load classes.');
    } finally {
      if (isCurrent()) setLoading(false);
    }
  }, [branchId, isTeacher, loadDataLatest]);

  useEffect(() => {
    loadData();
  }, [loadData]);

  const visibleClasses = useMemo(() => {
    if (!teacherSectionIds) return classes;
    return classes
      .map((c) => {
        const secs = c.sections.filter((s) => teacherSectionIds.has(s.id));
        return { ...c, sections: secs, studentCount: secs.reduce((a, s) => a + s.studentCount, 0) };
      })
      .filter((c) => c.sections.length > 0);
  }, [classes, teacherSectionIds]);

  const allSections = useMemo(
    () => visibleClasses.flatMap((c) => c.sections.map((s) => ({ ...s, class_name: c.name }))),
    [visibleClasses]
  );

  const manage = onManage ? (
    <button onClick={onManage} className="inline-flex items-center gap-1.5 px-3 py-2 rounded-xl border border-[#ded9cf] bg-white text-xs font-semibold text-slate-700 hover:text-[#a3161b]">
      <Settings2 className="w-3.5 h-3.5" /> Manage classes
    </button>
  ) : null;

  if (loading) {
    return (
      <div className="space-y-6 max-w-7xl mx-auto">
        <PageHead title="Classes" sub="Loading classes…" onBack={onExit} />
        <Card><p className="text-sm text-slate-500 py-8 text-center">Loading classes and sections…</p></Card>
      </div>
    );
  }

  if (error) {
    return (
      <div className="space-y-6 max-w-7xl mx-auto">
        <PageHead title="Classes" sub="Could not load classes" onBack={onExit} />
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

  const modal = addModal && (
    <AddClassOrSectionModal
      branchId={branchId}
      mode={addModal.mode}
      classes={classes}
      rooms={rooms}
      defaultClassId={addModal.classId}
      onClose={() => setAddModal(null)}
      onAdded={() => { setAddModal(null); loadData(); }}
    />
  );

  if (nav.v === 'home') {
    return (
      <div className="space-y-6 max-w-7xl mx-auto">
        {modal}
        <PageHead
          title="Classes"
          sub={`${currentBranch?.name || 'Campus'} · ${allSections.length} sections`}
          onBack={onExit}
          right={
            <span className="inline-flex gap-2">
              {manage}
              {isAdminOrPrincipal && (
                <button onClick={() => setAddModal({ mode: 'class' })} className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-xl bg-[#a3161b] text-white text-xs font-semibold hover:bg-[#8f1218] transition">
                  + Add class
                </button>
              )}
            </span>
          }
        />
        {visibleClasses.length === 0 ? (
          <Empty text={isTeacher ? 'No classes are assigned to you yet.' : 'No classes created for this branch yet.'} />
        ) : (
          <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
            {visibleClasses.map((c) => (
              <PickCard
                key={c.id}
                icon={<StandardIcon id={stdIconId(c.name)} />}
                title={c.name}
                lines={[`${c.sections.length} ${c.sections.length === 1 ? 'Section' : 'Sections'}`, `${c.studentCount} Students`]}
                onClick={() => setNav({ v: 'cls', clsId: c.id })}
              />
            ))}
          </div>
        )}
      </div>
    );
  }

  if (nav.v === 'cls') {
    const cls = visibleClasses.find((c) => c.id === nav.clsId);
    if (!cls) {
      return (
        <div className="space-y-6 max-w-7xl mx-auto">
          <PageHead title="Classes" onBack={() => setNav({ v: 'home' })} />
          <Empty text="Class not found." />
        </div>
      );
    }
    return (
      <div className="space-y-6 max-w-7xl mx-auto">
        {modal}
        <PageHead
          title={cls.name}
          sub={`${cls.sections.length} sections · ${cls.studentCount} students`}
          onBack={() => setNav({ v: 'home' })}
          crumbs={[{ label: 'Classes', onClick: () => setNav({ v: 'home' }) }, { label: cls.name }]}
          right={
            isAdminOrPrincipal ? (
              <button onClick={() => setAddModal({ mode: 'section', classId: cls.id })} className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-xl bg-[#a3161b] text-white text-xs font-semibold hover:bg-[#8f1218] transition">
                + Add section
              </button>
            ) : undefined
          }
        />
        {cls.sections.length === 0 ? (
          <Empty text={`No sections in ${cls.name} yet.`} />
        ) : (
          <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-4 gap-3">
            {cls.sections.map((s) => (
              <button key={s.id} onClick={() => setNav({ v: 'sec', secId: s.id })} className="mt-tile mt-tile-card text-left rounded-2xl bg-white border border-[#f0e8de] p-4">
                <GroupIcon kind="section" className="w-12 h-12" />
                <p className="mt-2 text-sm font-bold text-slate-900">Section {s.name}</p>
                <p className="text-[11px] text-slate-500">{s.studentCount} students</p>
                <p className="text-[11px] text-slate-700 mt-1 font-medium truncate">Class teacher: {s.class_teacher_name || <span className="text-slate-400 font-normal">not assigned</span>}</p>
                <p className="text-[11px] text-slate-500 mt-1">
                  {s.default_batch_name || 'No default batch'}
                  {s.room_number ? ` · Room ${s.room_number}` : ''}
                </p>
              </button>
            ))}
          </div>
        )}
      </div>
    );
  }

  const sec = allSections.find((s) => s.id === nav.secId);
  if (!sec) {
    return (
      <div className="space-y-6 max-w-7xl mx-auto">
        <PageHead title="Section" onBack={() => setNav({ v: 'home' })} />
        <Empty text="Section not found." />
      </div>
    );
  }

  return (
    <SectionDetailPage
      branchId={branchId}
      sec={sec}
      isAdminOrPrincipal={isAdminOrPrincipal}
      tab={nav.tab || 'Students'}
      setTab={(t) => setNav({ v: 'sec', secId: sec.id, tab: t })}
      onBack={() => setNav({ v: 'cls', clsId: sec.class_id })}
      onHome={() => setNav({ v: 'home' })}
      onReload={loadData}
    />
  );
};

const SectionDetailPage: React.FC<{
  branchId: string;
  sec: ApiSection & { class_name: string };
  isAdminOrPrincipal: boolean;
  tab: string;
  setTab: (t: string) => void;
  onBack: () => void;
  onHome: () => void;
  onReload?: () => void;
}> = ({ branchId, sec, isAdminOrPrincipal, tab, setTab, onBack, onHome, onReload }) => {
  const [teacherId, setTeacherId] = useState(sec.class_teacher_id || '');
  const [teacherName, setTeacherName] = useState(sec.class_teacher_name || '');
  const [teacherOptions, setTeacherOptions] = useState<{ id: string; name: string; department: string }[]>([]);
  useEffect(() => {
    if (!isAdminOrPrincipal) return;
    apiFetch<{ teachers: { id: string; name: string; department: string }[] }>(`/classes/class-teacher-options?section_id=${sec.id}`).then((r) => setTeacherOptions(r.teachers || [])).catch(() => setTeacherOptions([]));
  }, [sec.id, isAdminOrPrincipal]);
  const changeTeacher = async (id: string) => {
    try {
      const r = await apiFetch<{ class_teacher_name: string | null }>(`/classes/sections/${sec.id}/class-teacher`, { method: 'PUT', body: JSON.stringify({ teacher_id: id || null }) });
      setTeacherId(id);
      setTeacherName(r.class_teacher_name || '');
      showToast(id ? 'Class teacher saved.' : 'Class teacher removed.', 'success');
      onReload?.();
    } catch (e: any) {
      showToast(e?.message || 'Could not save the class teacher.', 'error');
    }
  };
  const [students, setStudents] = useState<ApiStudent[]>([]);
  const [ttEntries, setTtEntries] = useState<ApiTimetableEntry[]>([]);
  const [ttBreaks, setTtBreaks] = useState<ApiBreak[]>([]);
  const [loading, setLoading] = useState(true);
  const [q, setQ] = useState('');
  const [openId, setOpenId] = useState<string | null>(null);
  const { user: me } = useAuth();

  useEffect(() => {
    let active = true;
    setLoading(true);
    const loadStu = apiFetch<{ students: ApiStudent[] }>(`/students?branch_id=${branchId}&section_id=${sec.id}`)
      .then((r) => (active ? setStudents(r.students || []) : undefined))
      .catch(() => (active ? setStudents([]) : undefined));

    const loadTt = isAdminOrPrincipal
      ? apiFetch<{ groups: { section_id: string; entries: ApiTimetableEntry[]; breaks?: ApiBreak[] }[] }>(`/timetable-generator/all-classes?branch_id=${branchId}`)
          .then((r) => {
            if (!active) return;
            const grp = (r.groups || []).find((g) => g.section_id === sec.id);
            setTtEntries(grp?.entries || []);
            setTtBreaks(grp?.breaks || []);
          })
          .catch(() => { if (active) { setTtEntries([]); setTtBreaks([]); } })
      : apiFetch<{ timetable: (ApiTimetableEntry & { section_id: string })[]; breaks?: Record<string, ApiBreak[]> }>('/teachers/me/timetable')
          .then((r) => {
            if (!active) return;
            setTtEntries((r.timetable || []).filter((e) => e.section_id === sec.id));
            setTtBreaks(r.breaks?.[sec.id] || []);
          })
          .catch(() => { if (active) { setTtEntries([]); setTtBreaks([]); } });

    Promise.all([loadStu, loadTt]).finally(() => { if (active) setLoading(false); });
    return () => { active = false; };
  }, [branchId, sec.id, isAdminOrPrincipal]);

  const filtered = students.filter((s) => !q || s.name.toLowerCase().includes(q.toLowerCase()) || s.register_number.toLowerCase().includes(q.toLowerCase()));
  const days = useMemo(() => [...new Set(ttEntries.map((e) => e.day_of_week))], [ttEntries]);
  const [day, setDay] = useState<string>('');
  const activeDay = day && days.includes(day) ? day : (days[0] || '');

  if (openId) {
    return (
      <RealStudentProfileView
        studentId={openId}
        canEdit={['ADMIN', 'PRINCIPAL', 'HOD', 'TEACHER'].includes(me?.role || '')}
        onBack={() => setOpenId(null)}
        onHome={onHome}
        onClass={() => setOpenId(null)}
        onSection={() => setOpenId(null)}
      />
    );
  }

  return (
    <div className="space-y-5 max-w-7xl mx-auto">
      <PageHead
        title={`${sec.class_name} - ${sec.name}`}
        sub={`${sec.default_batch_name || 'Standard'} · ${students.length} students${sec.room_number ? ` · Room ${sec.room_number}` : ''} · Class teacher: ${teacherName || 'not assigned'}`}
        onBack={onBack}
        crumbs={[
          { label: 'Classes', onClick: onHome },
          { label: sec.class_name, onClick: onBack },
          { label: `Section ${sec.name}` },
        ]}
      />
      {isAdminOrPrincipal && (
        <label className="flex flex-wrap items-center gap-3 rounded-2xl bg-white border border-[#f0e8de] px-4 py-3">
          <span className="text-xs font-semibold text-slate-600">Class teacher</span>
          <select className="min-w-56 px-3 py-2 rounded-xl border border-[#ded9cf] bg-white text-sm" value={teacherId} onChange={(e) => changeTeacher(e.target.value)}>
            <option value="">Not assigned</option>
            {teacherOptions.map((t) => <option key={t.id} value={t.id}>{t.name}{t.department ? ` · ${t.department}` : ''}</option>)}
          </select>
          <span className="text-[10px] text-slate-400">Only faculty who are not class teacher of another section are listed.</span>
        </label>
      )}
      <div className="grid grid-cols-2 sm:grid-cols-3 gap-3">
        <StatCard label="Students" value={students.length} tone="slate" />
        <StatCard label="Active" value={students.filter((s) => s.is_active === 1).length} tone="green" />
        <StatCard label="Timetable periods" value={ttEntries.length} tone="gold" />
      </div>
      <TabBar items={['Students', 'Timetable']} value={tab} onChange={setTab} />
      {loading ? (
        <Card><p className="text-sm text-slate-500 py-8 text-center">Loading section data…</p></Card>
      ) : tab === 'Students' ? (
        <div className="space-y-4">
          <div className="flex justify-end">
            <input value={q} onChange={(e) => setQ(e.target.value)} placeholder="Search student or roll number" className="w-full sm:w-64 px-3.5 py-2 text-sm rounded-xl border border-[#ded9cf] bg-white outline-none focus:border-[#a3161b]" />
          </div>
          {filtered.length === 0 ? (
            <Empty text="No students in this section." />
          ) : (
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
              {filtered.map((s, idx) => (
                <div key={s.id} role="button" tabIndex={0} onClick={() => setOpenId(String(s.id))} onKeyDown={(e) => { if (e.key === 'Enter') setOpenId(String(s.id)); }} className="rounded-2xl border border-[#ece4da] bg-white p-3 flex items-center gap-3 cursor-pointer hover:border-[#a3161b] hover:shadow-sm transition">
                  <span className="w-7 text-xs font-semibold text-slate-500 text-right shrink-0">{idx + 1}.</span>
                  <Avatar name={s.name} src={s.photo_url || undefined} pid={s.id} size={46} square />
                  <div className="min-w-0 flex-1">
                    <p className="text-sm font-semibold text-slate-900 truncate">{s.name}</p>
                    <p className="text-xs text-slate-500">Roll: {s.register_number} · {s.batch_name}</p>
                  </div>
                  <Pill tone={s.is_active === 1 ? 'green' : 'grey'}>{s.is_active === 1 ? 'Active' : 'Inactive'}</Pill>
                </div>
              ))}
            </div>
          )}
        </div>
      ) : (
        <Card
          title="Class timetable"
          right={
            days.length > 0 ? (
              <div className="flex gap-1.5 flex-wrap">
                {days.map((d) => <Chip key={d} active={activeDay === d} onClick={() => setDay(d)}>{d}</Chip>)}
              </div>
            ) : undefined
          }
        >
          {ttEntries.length === 0 ? (
            <Empty text="No timetable entries published for this section yet." />
          ) : (
            <ul className="divide-y divide-[#f3ede6]">
              {ttEntries
                .filter((e) => e.day_of_week === activeDay)
                .map((e) => (
                  <React.Fragment key={e.id}>
                    <li className="py-2.5 flex items-center gap-3">
                      <span className="w-36 shrink-0 text-xs">
                        <b className="block text-slate-900">{e.start_time} – {e.end_time}</b>
                        <span className="text-slate-500">Period {e.period_number}</span>
                      </span>
                      <span className="min-w-0 flex-1">
                        <b className="block text-sm text-slate-900 truncate">{e.subject_name}</b>
                        {e.teacher_name && <span className="text-xs text-slate-500 truncate block">{e.teacher_name}</span>}
                      </span>
                      <Pill tone="grey">Room {e.room_number}</Pill>
                    </li>
                    {ttBreaks
                      .filter((b) => b.after_period === e.period_number && b.saturday === (activeDay === 'Saturday'))
                      .map((b, i) => (
                        <li key={`${e.id}-b${i}`} className="py-1.5 flex items-center gap-3 bg-[#faf6ef]">
                          <span className="w-36 shrink-0 text-xs text-slate-600">{b.start} – {b.end}</span>
                          <span className="min-w-0 flex-1 text-xs font-semibold text-[#8a5a14]">{b.label}</span>
                        </li>
                      ))}
                  </React.Fragment>
                ))}
            </ul>
          )}
        </Card>
      )}
    </div>
  );
};

const AddClassOrSectionModal: React.FC<{
  branchId: string;
  mode: 'class' | 'section';
  classes: ApiClass[];
  rooms: ApiRoom[];
  defaultClassId?: string;
  onClose: () => void;
  onAdded: () => void;
}> = ({ branchId, mode, classes, rooms, defaultClassId, onClose, onAdded }) => {
  const [name, setName] = useState('');
  const [classId, setClassId] = useState(defaultClassId || classes[0]?.id || '');
  const [roomId, setRoomId] = useState('');
  const [teacherId, setTeacherId] = useState('');
  const [teachers, setTeachers] = useState<{ id: string; name: string; department: string }[]>([]);
  const [err, setErr] = useState('');
  const [busy, setBusy] = useState(false);

  const inp = 'w-full px-3 py-2 rounded-xl border border-[#ded9cf] bg-white text-sm text-slate-900 outline-none focus:border-[#a3161b]';

  // Faculty who are not already the class teacher of another section.
  useEffect(() => {
    apiFetch<{ teachers: { id: string; name: string; department: string }[] }>('/classes/class-teacher-options').then((r) => setTeachers(r.teachers || [])).catch(() => setTeachers([]));
  }, []);

  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!name.trim()) return setErr(mode === 'class' ? 'Enter a class name.' : 'Enter a section name.');
    setBusy(true);
    setErr('');
    try {
      if (mode === 'class') {
        await apiFetch('/classes', {
          method: 'POST',
          body: JSON.stringify({ name: name.trim(), branch_id: branchId || undefined, class_teacher_id: teacherId || null }),
        });
        showToast('Class created successfully.', 'success');
      } else {
        await apiFetch(`/classes/${classId}/sections`, {
          method: 'POST',
          body: JSON.stringify({ name: name.trim(), room_id: roomId || null, class_teacher_id: teacherId || null }),
        });
        showToast('Section added successfully.', 'success');
      }
      onAdded();
    } catch (e: any) {
      setErr(e?.message || 'Failed to save.');
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="fixed inset-0 z-[70] bg-slate-900/50 flex items-center justify-center p-4" onClick={onClose}>
      <form onClick={(e) => e.stopPropagation()} onSubmit={submit} className="bg-white rounded-3xl shadow-2xl w-full max-w-md flex flex-col">
        <div className="flex items-center justify-between px-5 py-4 border-b border-[#f0ebe4]">
          <h3 className="text-base font-bold font-heading text-slate-900">{mode === 'class' ? 'Add class' : 'Add section'}</h3>
          <button type="button" onClick={onClose} aria-label="Close" className="p-1.5 rounded-lg text-slate-500 hover:bg-slate-100"><X className="w-4 h-4" /></button>
        </div>
        <div className="p-5 space-y-3">
          {mode === 'section' && (
            <label className="block">
              <span className="block text-xs font-semibold text-slate-600 mb-1">Class</span>
              <select className={inp} value={classId} onChange={(e) => setClassId(e.target.value)} disabled={!!defaultClassId}>
                {classes.map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}
              </select>
            </label>
          )}
          <label className="block">
            <span className="block text-xs font-semibold text-slate-600 mb-1">{mode === 'class' ? 'Class name *' : 'Section name *'}</span>
            <input className={inp} value={name} onChange={(e) => setName(e.target.value)} autoFocus placeholder={mode === 'class' ? 'e.g. 1 PUC' : 'e.g. A'} />
          </label>
          <label className="block">
            <span className="block text-xs font-semibold text-slate-600 mb-1">
              {mode === 'class' ? 'Class teacher of section A (optional)' : 'Class teacher (optional)'}
            </span>
            <select className={inp} value={teacherId} onChange={(e) => setTeacherId(e.target.value)}>
              <option value="">Not assigned</option>
              {teachers.map((t) => <option key={t.id} value={t.id}>{t.name}{t.department ? ` · ${t.department}` : ''}</option>)}
            </select>
            <span className="block text-[10px] text-slate-400 mt-1">Faculty who already are class teacher of another section are not listed.</span>
          </label>
          {mode === 'section' && rooms.length > 0 && (
            <label className="block">
              <span className="block text-xs font-semibold text-slate-600 mb-1">Room (optional)</span>
              <select className={inp} value={roomId} onChange={(e) => setRoomId(e.target.value)}>
                <option value="">Not assigned</option>
                {rooms.map((r) => <option key={r.id} value={r.id}>Room {r.room_number} (Floor {r.floor})</option>)}
              </select>
            </label>
          )}
        </div>
        <div className="px-5 py-4 border-t border-[#f0ebe4] flex items-center justify-between gap-3">
          <p className="text-xs text-red-600 min-h-4">{err}</p>
          <div className="flex gap-2">
            <button type="button" onClick={onClose} className="px-4 py-2 rounded-xl border border-[#ded9cf] text-sm font-semibold text-slate-700">Cancel</button>
            <button type="submit" disabled={busy} className="px-4 py-2 rounded-xl bg-[#a3161b] disabled:opacity-60 text-white text-sm font-semibold hover:bg-[#8f1218]">
              {busy ? 'Saving…' : 'Save'}
            </button>
          </div>
        </div>
      </form>
    </div>
  );
};
