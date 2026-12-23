import React, { useCallback, useEffect, useMemo, useState } from 'react';
import { Eye, EyeOff, FileText, KeyRound, RefreshCw, Settings2, X } from 'lucide-react';
import { useLatestRequest } from './latest';
import { apiFetch } from '../services/api';
import { useAuth } from '../context/AuthContext';
import { showToast } from '../utils/toast';
import { doneOpen, hasReturn, peekOpen, returnBack, usePS } from './persist';
import { Avatar, Card, Chip, EditableCard, Empty, PageHead, PhotoBox, PickCard, Pill, StandardIcon, TabBar } from './uiPeople';
import { StudentTestAnalysis } from './StudentViews';
import { loadRealStudent, studentTests, type ApiAnalysisTest, type Student as SampleStudent } from './sampleData';

interface ApiSection {
  id: string;
  class_id: string;
  name: string;
  default_batch_id: string | null;
  default_batch_name: string | null;
  room_number: string | null;
  studentCount: number;
}

interface ApiClass {
  id: string;
  name: string;
  sections: ApiSection[];
  studentCount: number;
}

interface ApiBatch {
  id: string;
  name: string;
  code: string;
}

interface ApiStudentSummary {
  id: string;
  register_number: string;
  name: string;
  phone: string | null;
  photo_url: string | null;
  residence_status: string;
  admission_type: string;
  is_active: number;
  class_id: string;
  section_id: string;
  batch_id: string;
  class_name: string;
  section_name: string;
  batch_name: string;
}

interface ApiStudentDetail {
  id: string;
  register_number: string;
  name: string;
  photo_url: string | null;
  date_of_birth: string | null;
  gender: string | null;
  phone: string | null;
  email: string | null;
  address: string | null;
  parent_name: string;
  parent_phone: string;
  parent_email: string | null;
  class_id: string;
  section_id: string;
  batch_id: string;
  sslc_result: string | null;
  residence_status: string;
  admission_type: string;
  is_active: number;
  class_name: string;
  section_name: string;
  batch_name: string;
}

interface ApiDoc {
  id: string;
  doc_type: string;
  file_url: string;
  uploaded_at: string;
}

type Nav = { v: 'home' } | { v: 'cls'; clsId: string } | { v: 'sec'; secId: string } | { v: 'stu'; id: string };

const stdIconId = (name: string) => (/2|ii/i.test(name) ? '12' : /long|lt/i.test(name) ? 'LT' : '11');

export const StudentsAcademic: React.FC<{ onExit: () => void; onManage?: () => void; only?: string[]; staffId?: string }> = ({ onExit, onManage, only, staffId }) => {
  const { user, currentBranch } = useAuth();
  const branchId = currentBranch?.id || '';
  const open = peekOpen('student');
  const [nav, setNav] = usePS<Nav>('students', 'nav', { v: 'home' }, open ? { v: 'stu', id: open } : undefined);
  const [via, setVia] = usePS<boolean>('students', 'via', false, open ? true : undefined);
  useEffect(() => { if (open) doneOpen('student'); }, []); // eslint-disable-line react-hooks/exhaustive-deps

  const [classes, setClasses] = useState<ApiClass[]>([]);
  const [batches, setBatches] = useState<ApiBatch[]>([]);
  const [teacherSectionIds, setTeacherSectionIds] = useState<string[] | null>(null);
  const [classTeacherSectionIds, setClassTeacherSectionIds] = useState<Set<string>>(new Set());
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const isTeacher = user?.role === 'TEACHER';
  const canAdd = ['ADMIN', 'PRINCIPAL', 'HOD'].includes(user?.role || '');
  const canEdit = ['ADMIN', 'PRINCIPAL', 'HOD', 'TEACHER'].includes(user?.role || '');
  void only;
  void staffId;

  const loadBaseLatest = useLatestRequest();
  const loadBase = useCallback(async () => {
    const isCurrent = loadBaseLatest();
    setLoading(true);
    setError(null);
    try {
      const [clsRes, optRes] = await Promise.all([
        apiFetch<{ classes: ApiClass[] }>(`/classes?branch_id=${branchId}`),
        apiFetch<{ batches: ApiBatch[] }>(`/students/options/classes-batches?branch_id=${branchId}`).catch(() => ({ batches: [] })),
      ]);
      if (!isCurrent()) return;
      setClasses(clsRes.classes || []);
      setBatches(optRes.batches || []);

      if (isTeacher) {
        const [meProf, meTt] = await Promise.all([
          apiFetch<{ assignments?: { section_id: string; is_class_teacher?: boolean }[] }>('/teachers/me/profile').catch(() => ({ assignments: [] })),
          apiFetch<{ timetable?: { section_id: string }[] }>('/teachers/me/timetable').catch(() => ({ timetable: [] })),
        ]);
        if (!isCurrent()) return;
        const ids = new Set<string>();
        const ctIds = new Set<string>();
        (meProf.assignments || []).forEach((a) => {
          if (a.section_id) {
            ids.add(a.section_id);
            if (a.is_class_teacher) ctIds.add(a.section_id);
          }
        });
        (meTt.timetable || []).forEach((t) => {
          if (t.section_id) ids.add(t.section_id);
        });
        setTeacherSectionIds([...ids]);
        setClassTeacherSectionIds(ctIds);
      } else {
        setTeacherSectionIds(null);
      }
    } catch (e: any) {
      if (isCurrent()) setError(e?.message || 'Failed to load classes and students.');
    } finally {
      if (isCurrent()) setLoading(false);
    }
  }, [branchId, isTeacher, loadBaseLatest]);

  useEffect(() => {
    loadBase();
  }, [loadBase]);

  const allSections = useMemo(() => classes.flatMap((c) => c.sections.map((s) => ({ ...s, class_name: c.name }))), [classes]);

  const manage = onManage ? (
    <button onClick={onManage} className="inline-flex items-center gap-1.5 px-3 py-2 rounded-xl border border-[#ded9cf] bg-white text-xs font-semibold text-slate-700 hover:text-[#a3161b]">
      <Settings2 className="w-3.5 h-3.5" /> Manage records
    </button>
  ) : null;

  if (loading) {
    return (
      <div className="space-y-6 max-w-7xl mx-auto">
        <PageHead title="Students" sub="Loading students…" onBack={onExit} />
        <Card><p className="text-sm text-slate-500 py-8 text-center">Loading classes and student roster…</p></Card>
      </div>
    );
  }

  if (error) {
    return (
      <div className="space-y-6 max-w-7xl mx-auto">
        <PageHead title="Students" sub="Could not load students" onBack={onExit} />
        <Card>
          <div className="py-8 text-center space-y-3">
            <p className="text-sm text-red-700 font-semibold">{error}</p>
            <button onClick={loadBase} className="inline-flex items-center gap-2 px-4 py-2 rounded-xl bg-[#a3161b] text-white text-xs font-bold hover:bg-[#8f1218]">
              <RefreshCw className="w-3.5 h-3.5" /> Try again
            </button>
          </div>
        </Card>
      </div>
    );
  }

  if (isTeacher && teacherSectionIds !== null && (nav.v === 'home' || nav.v === 'cls')) {
    const mine = allSections.filter((s) => teacherSectionIds.includes(s.id));
    const own = mine.filter((s) => classTeacherSectionIds.has(s.id));
    const other = mine.filter((s) => !classTeacherSectionIds.has(s.id));
    const Grid = ({ list, badge }: { list: typeof mine; badge?: string }) => (
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-4">
        {list.map((s) => (
          <button key={s.id} onClick={() => setNav({ v: 'sec', secId: s.id })} className="mt-tile mt-tile-card text-left rounded-2xl bg-white p-4">
            <div className="flex items-start justify-between gap-2">
              <p className="text-sm font-bold text-slate-900 font-heading">{s.class_name} - {s.name}</p>
              {badge && <span className="text-[10px] font-bold px-2 py-0.5 rounded-full bg-[#a3161b] text-white">{badge}</span>}
            </div>
            <p className="text-[11px] text-slate-500">{s.default_batch_name || 'Standard'}</p>
            <p className="mt-4 text-xs text-slate-600">Total students: <b className="text-slate-900">{s.studentCount}</b></p>
          </button>
        ))}
      </div>
    );
    return (
      <div className="space-y-6 max-w-7xl mx-auto">
        <PageHead title="My class students" sub={`${mine.length} classes you teach`} onBack={onExit} />
        {mine.length === 0 ? (
          <Empty text="No classes are assigned to you yet." />
        ) : (
          <div className="space-y-6">
            {own.length > 0 && <div><h3 className="text-sm font-bold font-heading text-slate-900 mb-2">Class you are class teacher of ({own.length})</h3><Grid list={own} badge="Class teacher" /></div>}
            {other.length > 0 && <div><h3 className="text-sm font-bold font-heading text-slate-900 mb-2">Other classes you teach ({other.length})</h3><Grid list={other} /></div>}
          </div>
        )}
      </div>
    );
  }

  if (nav.v === 'home') {
    const total = classes.reduce((a, c) => a + c.studentCount, 0);
    return (
      <div className="space-y-6 max-w-7xl mx-auto">
        <PageHead
          title="Students"
          sub={`${currentBranch?.name || 'Campus'} · ${total} students across ${allSections.length} sections`}
          onBack={onExit}
          right={manage}
        />
        {classes.length === 0 ? (
          <Empty text="No classes found for this branch yet." />
        ) : (
          <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
            {classes.map((c) => (
              <PickCard
                key={c.id}
                icon={<StandardIcon id={stdIconId(c.name)} />}
                title={c.name}
                lines={[`${c.sections.length} Sections`, `${c.studentCount} Students`]}
                onClick={() => setNav({ v: 'cls', clsId: c.id })}
              />
            ))}
          </div>
        )}
      </div>
    );
  }

  if (nav.v === 'cls') {
    const cls = classes.find((c) => c.id === nav.clsId);
    if (!cls) {
      return (
        <div className="space-y-6 max-w-7xl mx-auto">
          <PageHead title="Students" onBack={() => setNav({ v: 'home' })} />
          <Empty text="Class not found." />
        </div>
      );
    }
    return (
      <div className="space-y-6 max-w-7xl mx-auto">
        <PageHead
          title={cls.name}
          sub={`${cls.sections.length} Sections · ${cls.studentCount} Students`}
          onBack={() => setNav({ v: 'home' })}
          crumbs={[{ label: 'Students', onClick: () => setNav({ v: 'home' }) }, { label: cls.name }]}
        />
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-4">
          {cls.sections.length === 0 && (
            <Card><p className="text-sm text-slate-600">No sections in {cls.name} yet.</p></Card>
          )}
          {cls.sections.map((s) => (
            <button key={s.id} onClick={() => setNav({ v: 'sec', secId: s.id })} className="mt-tile mt-tile-card text-left rounded-2xl bg-white p-4">
              <p className="text-sm font-bold text-slate-900 font-heading">{cls.name} - {s.name}</p>
              <p className="text-[11px] text-slate-500">{s.default_batch_name || 'Standard'}{s.room_number ? ` · Room ${s.room_number}` : ''}</p>
              <p className="mt-4 text-xs text-slate-600">Total students: <b className="text-slate-900">{s.studentCount}</b></p>
            </button>
          ))}
        </div>
      </div>
    );
  }

  if (nav.v === 'sec') {
    const sec = allSections.find((s) => s.id === nav.secId);
    if (!sec) {
      return (
        <div className="space-y-6 max-w-7xl mx-auto">
          <PageHead title="Section" onBack={() => setNav({ v: 'home' })} />
          <Empty text="Section not found." />
        </div>
      );
    }
    const siblings = allSections.filter((s) => s.class_id === sec.class_id);
    return (
      <SectionStudentsView
        branchId={branchId}
        sec={sec}
        siblings={siblings}
        classes={classes}
        batches={batches}
        canAdd={canAdd}
        onBack={() => setNav({ v: 'cls', clsId: sec.class_id })}
        onHome={() => setNav({ v: 'home' })}
        onSwitchSection={(secId) => setNav({ v: 'sec', secId })}
        onOpenStudent={(id) => setNav({ v: 'stu', id })}
        onAdded={loadBase}
      />
    );
  }

  const backFromStudent = (sectionId?: string) => {
    if (via && hasReturn()) {
      setVia(false);
      returnBack();
    } else if (sectionId) {
      setNav({ v: 'sec', secId: sectionId });
    } else {
      setNav({ v: 'home' });
    }
  };

  return (
    <RealStudentProfileView
      studentId={nav.id}
      canEdit={canEdit}
      canResetPassword={user?.role === 'ADMIN'}
      onBack={backFromStudent}
      onHome={() => setNav({ v: 'home' })}
      onClass={(clsId) => setNav({ v: 'cls', clsId })}
      onSection={(secId) => setNav({ v: 'sec', secId })}
    />
  );
};

const SectionStudentsView: React.FC<{
  branchId: string;
  sec: ApiSection & { class_name: string };
  siblings: (ApiSection & { class_name: string })[];
  classes: ApiClass[];
  batches: ApiBatch[];
  canAdd: boolean;
  onBack: () => void;
  onHome: () => void;
  onSwitchSection: (id: string) => void;
  onOpenStudent: (id: string) => void;
  onAdded: () => void;
}> = ({ branchId, sec, siblings, classes, batches, canAdd, onBack, onHome, onSwitchSection, onOpenStudent, onAdded }) => {
  const [students, setStudents] = useState<ApiStudentSummary[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [tab, setTab] = useState<'All' | 'Deactivated Students'>('All');
  const [q, setQ] = useState('');
  const [adding, setAdding] = useState(false);

  const loadStudentsLatest = useLatestRequest();
  const loadStudents = useCallback(async () => {
    const isCurrent = loadStudentsLatest();
    setLoading(true);
    setError(null);
    try {
      const res = await apiFetch<{ students: ApiStudentSummary[] }>(`/students?branch_id=${branchId}&section_id=${sec.id}`);
      if (!isCurrent()) return;
      setStudents(res.students || []);
    } catch (e: any) {
      if (isCurrent()) setError(e?.message || 'Failed to load students.');
    } finally {
      if (isCurrent()) setLoading(false);
    }
  }, [branchId, sec.id, loadStudentsLatest]);

  useEffect(() => {
    loadStudents();
  }, [loadStudents]);

  const activeCount = students.filter((s) => s.is_active === 1).length;
  const inactiveCount = students.filter((s) => s.is_active !== 1).length;
  const filtered = students
    .filter((s) => (tab === 'All' ? s.is_active === 1 : s.is_active !== 1))
    .filter((s) => !q || s.name.toLowerCase().includes(q.toLowerCase()) || s.register_number.toLowerCase().includes(q.toLowerCase()));

  return (
    <div className="space-y-6 max-w-7xl mx-auto">
      <PageHead
        title={`${sec.class_name} - ${sec.name}`}
        sub={`${students.length} students · ${sec.default_batch_name || 'Standard'}`}
        onBack={onBack}
        crumbs={[
          { label: 'Students', onClick: onHome },
          { label: sec.class_name, onClick: onBack },
          { label: `Section ${sec.name}` },
        ]}
        right={
          <span className="inline-flex gap-2">
            {canAdd && (
              <button onClick={() => setAdding(true)} className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-xl bg-[#a3161b] text-white text-xs font-semibold hover:bg-[#8f1218] transition">
                + Add student
              </button>
            )}
            <select value={sec.id} onChange={(e) => onSwitchSection(e.target.value)} className="px-3 py-2 rounded-xl border border-[#ded9cf] bg-white text-xs font-semibold">
              {siblings.map((s) => <option key={s.id} value={s.id}>{s.class_name} - {s.name}</option>)}
            </select>
          </span>
        }
      />
      {adding && (
        <AddRealStudentModal
          branchId={branchId}
          classes={classes}
          batches={batches}
          defaultSectionId={sec.id}
          onClose={() => setAdding(false)}
          onAdded={() => { setAdding(false); loadStudents(); onAdded(); }}
        />
      )}
      <div className="space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="flex gap-2">
            <Chip active={tab === 'All'} onClick={() => setTab('All')}>All ({activeCount})</Chip>
            <Chip active={tab !== 'All'} onClick={() => setTab('Deactivated Students')}>Deactivated Students ({inactiveCount})</Chip>
          </div>
          <input value={q} onChange={(e) => setQ(e.target.value)} placeholder="Search name or register number" className="w-full sm:w-64 px-3.5 py-2 text-sm rounded-xl border border-[#ded9cf] bg-white outline-none focus:border-[#c7222a]" />
        </div>
        {loading ? (
          <Card><p className="text-center text-sm text-slate-500 py-8">Loading students…</p></Card>
        ) : error ? (
          <Card>
            <div className="py-8 text-center space-y-3">
              <p className="text-sm text-red-700 font-semibold">{error}</p>
              <button onClick={loadStudents} className="inline-flex items-center gap-2 px-4 py-2 rounded-xl bg-[#a3161b] text-white text-xs font-bold">
                <RefreshCw className="w-3.5 h-3.5" /> Try again
              </button>
            </div>
          </Card>
        ) : filtered.length === 0 ? (
          <Card><p className="text-center text-sm text-slate-500 py-8">No students in this section yet.</p></Card>
        ) : (
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
            {filtered.map((s, idx) => (
              <button key={s.id} onClick={() => onOpenStudent(s.id)} className="mt-tile-card text-left rounded-2xl border border-[#ece4da] bg-white p-3 flex items-center gap-3 hover:border-[#d9a85a] transition">
                <span className="w-7 text-xs font-semibold text-slate-500 text-right shrink-0">{idx + 1}.</span>
                <Avatar name={s.name} src={s.photo_url || undefined} pid={s.id} size={52} square />
                <span className="min-w-0">
                  <span className="block text-sm font-semibold text-slate-900 truncate">{s.name}</span>
                  <span className="block text-xs text-slate-500">Roll Number: {s.register_number}</span>
                </span>
              </button>
            ))}
          </div>
        )}
      </div>
    </div>
  );
};

/** The student's tests and answers from the server, shown with the same analysis screens as the demo data. */
const RealTestAnalysis: React.FC<{ profile: ApiStudentDetail }> = ({ profile }) => {
  const [student, setStudent] = useState<SampleStudent | null>(null);
  const [error, setError] = useState('');
  useEffect(() => {
    let live = true;
    setStudent(null); setError('');
    apiFetch<{ tests: ApiAnalysisTest[] }>(`/online-tests/student/${profile.id}/analysis/`)
      .then(({ tests }) => {
        if (!live) return;
        const sectionId = `real-${profile.section_id}`;
        const st: SampleStudent = {
          id: String(profile.id), sectionId, no: 0, name: profile.name, roll: profile.register_number, gender: profile.gender === 'Female' ? 'Female' : 'Male',
          sslc: profile.sslc_result || '-', hostel: null, warden: null, fatherName: profile.parent_name || '', fatherOccupation: '', phone: profile.phone || '',
          dob: profile.date_of_birth || '', blood: '', active: true, boarder: profile.residence_status === 'RESIDENT', deact: null, ability: 0.7, docs: [],
        };
        loadRealStudent({ id: sectionId, std: '12', stream: profile.batch_name || '', batch: profile.batch_name || '', code: profile.section_name, title: `${profile.class_name} - ${profile.section_name}`, subjects: [], classTeacherId: '', count: 1 }, st, tests);
        setStudent(st);
      })
      .catch((e: any) => live && setError(e?.message || 'Could not load the test analysis.'));
    return () => { live = false; };
  }, [profile.id]); // eslint-disable-line react-hooks/exhaustive-deps
  if (error) return <Card><p className="py-8 text-center text-sm text-red-700 font-semibold">{error}</p></Card>;
  if (!student) return <Card><p className="py-8 text-center text-sm text-slate-500">Loading test analysis…</p></Card>;
  if (!studentTests(student).length) return <Card><Empty text="No conducted tests with marks yet. Once a test has been taken, its analysis appears here." /></Card>;
  return <StudentTestAnalysis student={student} />;
};

// Admin only: type a new password for one student. They then sign in with their register number and it.
const ResetPasswordDialog: React.FC<{ studentId: string; name: string; register: string; onClose: () => void }> = ({ studentId, name, register, onClose }) => {
  const [password, setPassword] = useState('');
  const [show, setShow] = useState(false);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string | null>(null);

  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (password.length < 6) {
      setErr('The password must be at least 6 characters.');
      return;
    }
    setBusy(true);
    setErr(null);
    try {
      await apiFetch(`/students/${studentId}/password`, { method: 'POST', body: JSON.stringify({ password }) });
      showToast(`Password reset. ${name} signs in with ${register} and the new password.`, 'success');
      onClose();
    } catch (e: any) {
      setErr(e?.message || 'Could not reset the password.');
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/50 p-4" role="dialog" aria-modal="true" aria-labelledby="reset-pw-title">
      <form onSubmit={submit} className="w-full max-w-md rounded-3xl bg-white shadow-xl">
        <div className="flex items-center justify-between px-6 py-4 border-b border-slate-100">
          <h3 id="reset-pw-title" className="text-lg font-bold font-heading text-slate-900">Reset password</h3>
          <button type="button" onClick={onClose} aria-label="Close" className="p-1 text-slate-500 hover:text-slate-800"><X className="w-5 h-5" /></button>
        </div>
        <div className="px-6 py-5 space-y-3">
          <p className="text-sm text-slate-600">
            New password for <span className="font-semibold text-slate-900">{name}</span>. They sign in with <span className="font-semibold text-slate-900">{register}</span> and this password.
          </p>
          <label htmlFor="reset-pw" className="block text-xs font-semibold text-slate-600">New password</label>
          <div className="relative">
            <input
              id="reset-pw"
              type={show ? 'text' : 'password'}
              autoComplete="new-password"
              autoFocus
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              className="w-full rounded-xl border border-slate-200 px-4 py-2.5 pr-11 text-sm focus:outline-none focus:ring-2 focus:ring-[#a3161b]/30"
            />
            <button type="button" onClick={() => setShow((s) => !s)} aria-label={show ? 'Hide password' : 'Show password'} className="absolute right-3 top-1/2 -translate-y-1/2 text-slate-500">
              {show ? <EyeOff className="w-4 h-4" /> : <Eye className="w-4 h-4" />}
            </button>
          </div>
          {err && <p className="text-xs font-semibold text-red-700">{err}</p>}
        </div>
        <div className="flex justify-end gap-3 px-6 py-4 border-t border-slate-100">
          <button type="button" onClick={onClose} className="px-5 py-2 rounded-xl border border-slate-200 text-sm font-semibold text-slate-700">Cancel</button>
          <button type="submit" disabled={busy} className="px-5 py-2 rounded-xl bg-[#a3161b] text-white text-sm font-bold disabled:opacity-60">
            {busy ? 'Saving…' : 'Reset password'}
          </button>
        </div>
      </form>
    </div>
  );
};

export const RealStudentProfileView: React.FC<{
  studentId: string;
  canEdit: boolean;
  canResetPassword?: boolean;
  onBack: (sectionId?: string) => void;
  onHome: () => void;
  onClass: (clsId: string) => void;
  onSection: (secId: string) => void;
}> = ({ studentId, canEdit, canResetPassword, onBack, onHome, onClass, onSection }) => {
  const [resetOpen, setResetOpen] = useState(false);
  const [profile, setProfile] = useState<ApiStudentDetail | null>(null);
  const [docs, setDocs] = useState<ApiDoc[]>([]);
  const [theory, setTheory] = useState<any[]>([]);
  const [competitive, setCompetitive] = useState<any[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [tab, setTab] = useState('Test Analysis');

  const loadProfile = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [det, th, cmp] = await Promise.all([
        apiFetch<{ profile: ApiStudentDetail; documents: ApiDoc[] }>(`/students/${studentId}`),
        apiFetch<{ exams: any[] }>(`/students/${studentId}/marks/theory`).catch(() => ({ exams: [] })),
        apiFetch<{ exams: any[] }>(`/students/${studentId}/marks/competitive`).catch(() => ({ exams: [] })),
      ]);
      setProfile(det.profile);
      setDocs(det.documents || []);
      setTheory(th.exams || []);
      setCompetitive(cmp.exams || []);
    } catch (e: any) {
      setError(e?.message || 'Failed to load student profile.');
    } finally {
      setLoading(false);
    }
  }, [studentId]);

  useEffect(() => {
    loadProfile();
  }, [loadProfile]);

  if (loading) {
    return (
      <div className="space-y-6 max-w-7xl mx-auto">
        <PageHead title="Student profile" onBack={() => onBack()} />
        <Card><p className="text-sm text-slate-500 py-8 text-center">Loading student profile…</p></Card>
      </div>
    );
  }

  if (error || !profile) {
    return (
      <div className="space-y-6 max-w-7xl mx-auto">
        <PageHead title="Student profile" onBack={() => onBack()} />
        <Card>
          <div className="py-8 text-center space-y-3">
            <p className="text-sm text-red-700 font-semibold">{error || 'Student not found.'}</p>
            <button onClick={loadProfile} className="inline-flex items-center gap-2 px-4 py-2 rounded-xl bg-[#a3161b] text-white text-xs font-bold">
              <RefreshCw className="w-3.5 h-3.5" /> Try again
            </button>
          </div>
        </Card>
      </div>
    );
  }

  const handleSave = async (vals: Record<string, string>) => {
    try {
      await apiFetch(`/students/${profile.id}`, {
        method: 'PUT',
        body: JSON.stringify({
          name: vals.name,
          gender: vals.gender,
          date_of_birth: vals.dob || null,
          phone: vals.studentPhone,
          parent_name: vals.parentName,
          parent_phone: vals.parentPhone,
          sslc_result: vals.sslc,
          address: vals.address,
        }),
      });
      showToast('Student details updated.', 'success');
      loadProfile();
    } catch (e: any) {
      showToast(e?.message || 'Could not update student.', 'error');
    }
  };

  return (
    <div className="space-y-6 max-w-7xl mx-auto">
      <PageHead
        title={profile.name}
        sub={`${profile.class_name} - ${profile.section_name} · Roll ${profile.register_number}`}
        onBack={() => onBack(profile.section_id)}
        crumbs={[
          { label: 'Students', onClick: onHome },
          { label: profile.class_name, onClick: () => onClass(profile.class_id) },
          { label: `${profile.class_name} - ${profile.section_name}`, onClick: () => onSection(profile.section_id) },
          { label: profile.name },
        ]}
      />
      <div className="rounded-3xl bg-[#8f1218] text-white p-5 sm:p-6 flex flex-col sm:flex-row gap-5">
        <PhotoBox name={profile.name} src={profile.photo_url} uploadTo={canEdit ? `/students/${profile.id}/photo` : undefined} />
        <div className="min-w-0 flex-1">
          <h2 className="text-xl font-bold font-heading">{profile.name}</h2>
          <dl className="mt-2 grid grid-cols-1 sm:grid-cols-2 gap-x-8 gap-y-1 text-[13px] text-white/85">
            <div><dt className="inline text-white/60">Section: </dt><dd className="inline font-medium">{profile.class_name} - {profile.section_name}</dd></div>
            <div><dt className="inline text-white/60">Roll No: </dt><dd className="inline font-medium">{profile.register_number}</dd></div>
            <div><dt className="inline text-white/60">Batch: </dt><dd className="inline font-medium">{profile.batch_name}</dd></div>
            <div><dt className="inline text-white/60">SSLC: </dt><dd className="inline font-medium">{profile.sslc_result || '-'}</dd></div>
            <div><dt className="inline text-white/60">Parent: </dt><dd className="inline font-medium">{profile.parent_name} ({profile.parent_phone})</dd></div>
            <div><dt className="inline text-white/60">Residence: </dt><dd className="inline font-medium">{profile.residence_status === 'RESIDENT' ? 'Hostel Resident' : 'Day Scholar'}</dd></div>
          </dl>
        </div>
        {canResetPassword && (
          <div className="sm:self-start">
            <button
              type="button"
              onClick={() => setResetOpen(true)}
              className="inline-flex items-center gap-2 px-4 py-2 rounded-xl bg-white text-[#8f1218] text-xs font-bold hover:bg-white/90"
            >
              <KeyRound className="w-3.5 h-3.5" /> Reset password
            </button>
          </div>
        )}
      </div>
      {resetOpen && (
        <ResetPasswordDialog
          studentId={profile.id}
          name={profile.name}
          register={profile.register_number}
          onClose={() => setResetOpen(false)}
        />
      )}

      <TabBar items={['Test Analysis', 'Personal Details', 'Documents', 'Marks']} value={tab} onChange={setTab} />

      {tab === 'Test Analysis' && <RealTestAnalysis profile={profile} />}

      {tab === 'Personal Details' && (
        <EditableCard
          id={profile.id}
          title="Personal details"
          fields={[
            { key: 'name', label: 'Full name', value: profile.name || '', locked: !canEdit },
            { key: 'gender', label: 'Gender', value: profile.gender || '', locked: !canEdit },
            { key: 'dob', label: 'Date of birth', value: profile.date_of_birth || '', locked: !canEdit },
            { key: 'studentPhone', label: 'Student mobile', value: profile.phone || '', locked: !canEdit },
            { key: 'parentName', label: 'Parent name', value: profile.parent_name || '', locked: !canEdit },
            { key: 'parentPhone', label: 'Parent mobile', value: profile.parent_phone || '', locked: !canEdit },
            { key: 'sslc', label: 'SSLC result', value: profile.sslc_result || '', locked: !canEdit },
            { key: 'address', label: 'Address', value: profile.address || '', locked: !canEdit },
            { key: 'batch', label: 'Batch', value: profile.batch_name || '-', locked: true },
          ]}
          onSaved={canEdit ? handleSave : undefined}
        />
      )}

      {tab === 'Documents' && (
        <Card title="Documents" right={<Pill tone="gold">{docs.length} uploaded</Pill>}>
          {docs.length === 0 ? (
            <Empty text="No documents uploaded yet." />
          ) : (
            <ul className="divide-y divide-[#f3ede6]">
              {docs.map((d) => (
                <li key={d.id} className="flex items-center gap-3 py-3">
                  <span className="w-10 h-10 rounded-xl bg-[#fff1ee] text-[#a3161b] inline-flex items-center justify-center shrink-0">
                    <FileText className="w-5 h-5" />
                  </span>
                  <div className="min-w-0 flex-1">
                    <p className="text-sm font-semibold text-slate-900">{d.doc_type.replace(/_/g, ' ')}</p>
                    <p className="text-xs text-slate-500">Uploaded {new Date(d.uploaded_at).toLocaleDateString('en-IN')}</p>
                  </div>
                  <a href={d.file_url} target="_blank" rel="noreferrer" className="text-xs font-bold text-[#a3161b] hover:underline">View</a>
                </li>
              ))}
            </ul>
          )}
        </Card>
      )}

      {tab === 'Marks' && (
        <div className="space-y-4">
          <Card title="Theory exams">
            {theory.length === 0 ? (
              <Empty text="No theory exam marks recorded yet." />
            ) : (
              <ul className="divide-y divide-[#f3ede6]">
                {theory.map((ex: any) => (
                  <li key={ex.id} className="py-2.5 flex items-center justify-between text-sm">
                    <span className="font-semibold text-slate-900">{ex.title || ex.name}</span>
                    <span className="text-xs text-slate-600">{ex.total_obtained ?? '-'} / {ex.total_max ?? '-'}</span>
                  </li>
                ))}
              </ul>
            )}
          </Card>
          <Card title="Competitive exams">
            {competitive.length === 0 ? (
              <Empty text="No competitive exam marks recorded yet." />
            ) : (
              <ul className="divide-y divide-[#f3ede6]">
                {competitive.map((ex: any) => (
                  <li key={ex.id} className="py-2.5 flex items-center justify-between text-sm">
                    <span className="font-semibold text-slate-900">{ex.title || ex.name}</span>
                    <span className="text-xs text-slate-600">{ex.total_obtained ?? '-'} / {ex.total_max ?? '-'}</span>
                  </li>
                ))}
              </ul>
            )}
          </Card>
        </div>
      )}
    </div>
  );
};

const AddRealStudentModal: React.FC<{
  branchId: string;
  classes: ApiClass[];
  batches: ApiBatch[];
  defaultSectionId?: string;
  onClose: () => void;
  onAdded: () => void;
}> = ({ branchId, classes, batches, defaultSectionId, onClose, onAdded }) => {
  const allSecs = classes.flatMap((c) => c.sections.map((s) => ({ ...s, class_name: c.name })));
  const initialSec = allSecs.find((s) => s.id === defaultSectionId) || allSecs[0];
  const [sectionId, setSectionId] = useState(initialSec?.id || '');
  const [batchId, setBatchId] = useState(initialSec?.default_batch_id || batches[0]?.id || '');
  const [name, setName] = useState('');
  const [regNo, setRegNo] = useState('');
  const [gender, setGender] = useState('Male');
  const [dob, setDob] = useState('');
  const [parentName, setParentName] = useState('');
  const [parentPhone, setParentPhone] = useState('');
  const [sslc, setSslc] = useState('');
  const [residence, setResidence] = useState<'NON_RESIDENT' | 'RESIDENT'>('NON_RESIDENT');
  const [err, setErr] = useState('');
  const [busy, setBusy] = useState(false);

  const selectedSec = allSecs.find((s) => s.id === sectionId);
  const inp = 'w-full px-3 py-2 rounded-xl border border-[#ded9cf] bg-white text-sm text-slate-900 outline-none focus:border-[#a3161b]';

  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!selectedSec) return setErr('Select a class and section.');
    if (!name.trim() || !regNo.trim() || !parentName.trim() || !parentPhone.trim()) {
      return setErr('Name, register number, parent name, and parent phone are required.');
    }
    if (!batchId) return setErr('Select a batch.');
    setBusy(true);
    setErr('');
    try {
      const res = await apiFetch<any>('/students', {
        method: 'POST',
        body: JSON.stringify({
          branch_id: branchId || undefined,
          name: name.trim(),
          register_number: regNo.trim(),
          class_id: selectedSec.class_id,
          section_id: selectedSec.id,
          batch_id: batchId,
          gender: gender.toUpperCase(),
          date_of_birth: dob || undefined,
          parent_name: parentName.trim(),
          parent_phone: parentPhone.trim(),
          sslc_result: sslc.trim() || undefined,
          residence_status: residence,
          is_hostelite: residence === 'RESIDENT',
        }),
      });
      showToast(
        res.temporaryPassword ? `Student added. Login: ${res.username} / ${res.temporaryPassword}` : 'Student added successfully.',
        'success'
      );
      onAdded();
    } catch (e: any) {
      setErr(e?.message || 'Failed to add student.');
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="fixed inset-0 z-[70] bg-slate-900/50 flex items-center justify-center p-4" onClick={onClose}>
      <form onClick={(e) => e.stopPropagation()} onSubmit={submit} className="bg-white rounded-3xl shadow-2xl w-full max-w-xl max-h-[90vh] flex flex-col">
        <div className="flex items-center justify-between px-5 py-4 border-b border-[#f0ebe4]">
          <h3 className="text-base font-bold font-heading text-slate-900">Add student</h3>
          <button type="button" onClick={onClose} aria-label="Close" className="p-1.5 rounded-lg text-slate-500 hover:bg-slate-100"><X className="w-4 h-4" /></button>
        </div>
        <div className="p-5 overflow-y-auto grid grid-cols-1 sm:grid-cols-2 gap-3">
          <label className="block">
            <span className="block text-xs font-semibold text-slate-600 mb-1">Class &amp; Section *</span>
            <select className={inp} value={sectionId} onChange={(e) => setSectionId(e.target.value)} disabled={!!defaultSectionId}>
              {allSecs.length === 0 && <option value="">No sections yet</option>}
              {allSecs.map((s) => <option key={s.id} value={s.id}>{s.class_name} - {s.name}</option>)}
            </select>
          </label>
          <label className="block">
            <span className="block text-xs font-semibold text-slate-600 mb-1">Batch *</span>
            <select className={inp} value={batchId} onChange={(e) => setBatchId(e.target.value)}>
              {batches.map((b) => <option key={b.id} value={b.id}>{b.name}</option>)}
            </select>
          </label>
          <label className="block sm:col-span-2">
            <span className="block text-xs font-semibold text-slate-600 mb-1">Student name *</span>
            <input className={inp} value={name} onChange={(e) => setName(e.target.value)} autoFocus />
          </label>
          <label className="block">
            <span className="block text-xs font-semibold text-slate-600 mb-1">Register / Roll number *</span>
            <input className={inp} value={regNo} onChange={(e) => setRegNo(e.target.value)} placeholder="e.g. REG202601" />
          </label>
          <label className="block">
            <span className="block text-xs font-semibold text-slate-600 mb-1">Gender</span>
            <select className={inp} value={gender} onChange={(e) => setGender(e.target.value)}>
              <option value="Male">Male</option>
              <option value="Female">Female</option>
            </select>
          </label>
          <label className="block">
            <span className="block text-xs font-semibold text-slate-600 mb-1">Date of birth</span>
            <input className={inp} type="date" value={dob} onChange={(e) => setDob(e.target.value)} />
          </label>
          <label className="block">
            <span className="block text-xs font-semibold text-slate-600 mb-1">SSLC result</span>
            <input className={inp} value={sslc} onChange={(e) => setSslc(e.target.value)} placeholder="e.g. 92%" />
          </label>
          <label className="block">
            <span className="block text-xs font-semibold text-slate-600 mb-1">Parent name *</span>
            <input className={inp} value={parentName} onChange={(e) => setParentName(e.target.value)} />
          </label>
          <label className="block">
            <span className="block text-xs font-semibold text-slate-600 mb-1">Parent mobile *</span>
            <input className={inp} inputMode="tel" value={parentPhone} onChange={(e) => setParentPhone(e.target.value)} />
          </label>
          <label className="sm:col-span-2 flex items-center gap-2 text-sm text-slate-700">
            <input type="checkbox" checked={residence === 'RESIDENT'} onChange={(e) => setResidence(e.target.checked ? 'RESIDENT' : 'NON_RESIDENT')} />
            Stays in the hostel
          </label>
        </div>
        <div className="px-5 py-4 border-t border-[#f0ebe4] flex items-center justify-between gap-3">
          <p className="text-xs text-red-600 min-h-4">{err}</p>
          <div className="flex gap-2">
            <button type="button" onClick={onClose} className="px-4 py-2 rounded-xl border border-[#ded9cf] text-sm font-semibold text-slate-700">Cancel</button>
            <button type="submit" disabled={busy} className="px-4 py-2 rounded-xl bg-[#a3161b] disabled:opacity-60 text-white text-sm font-semibold hover:bg-[#8f1218]">
              {busy ? 'Saving…' : 'Add student'}
            </button>
          </div>
        </div>
      </form>
    </div>
  );
};
