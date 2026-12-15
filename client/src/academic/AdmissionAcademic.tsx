import React, { useCallback, useEffect, useMemo, useState } from 'react';
import { Plus, RefreshCw, Search, X } from 'lucide-react';
import { useLatestRequest } from './latest';
import { apiFetch } from '../services/api';
import { useAuth } from '../context/AuthContext';
import { showToast } from '../utils/toast';
import { Avatar, Card, Chip, Empty, PageHead, Pill, StatCard } from './uiPeople';
import { usePS } from './persist';

interface ApiStudent {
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

interface ApiStudentDetail extends ApiStudent {
  gender: string | null;
  parent_name: string;
  parent_phone: string;
  sslc_result: string | null;
  created_at: string;
}

interface OptionsRes {
  classes: { id: string; name: string }[];
  sections: { id: string; class_ref_id: string; name: string }[];
  batches: { id: string; name: string; code: string }[];
}

const ADMISSION_TYPES = [
  { key: '1ST_PU', label: '1st PU' },
  { key: '2ND_PU', label: '2nd PU' },
  { key: 'LONG_TERM', label: 'Long Term' },
] as const;

const TYPE_LABEL: Record<string, string> = {
  '1ST_PU': '1st PU',
  '2ND_PU': '2nd PU',
  LONG_TERM: 'Long Term',
};

const T = 'admission';

interface Application {
  id: string;
  name: string;
  gender: string | null;
  phone: string | null;
  parent_name: string;
  parent_phone: string;
  sslc_result: string | null;
  previous_school: string | null;
  admission_type: string;
  stream: string | null;
  wants_hostel: boolean;
  stage: string;
  note: string | null;
  student_id: string | null;
  created_at: string | null;
  updated_at: string | null;
}

// Order of the pipeline; ADMITTED is reached only through "Admit", REJECTED sits outside the flow.
const STAGES = [
  { key: 'ENQUIRY', label: 'Enquiry' },
  { key: 'APPLIED', label: 'Applied' },
  { key: 'DOCUMENTS_VERIFIED', label: 'Documents verified' },
  { key: 'SEAT_OFFERED', label: 'Seat offered' },
  { key: 'FEE_PAID', label: 'Fee paid' },
  { key: 'ADMITTED', label: 'Admitted' },
  { key: 'REJECTED', label: 'Rejected' },
] as const;
const STAGE_LABEL: Record<string, string> = Object.fromEntries(STAGES.map((s) => [s.key, s.label]));
const OPEN_STAGES = ['ENQUIRY', 'APPLIED', 'DOCUMENTS_VERIFIED', 'SEAT_OFFERED', 'FEE_PAID'];
const stageTone = (stage: string): 'green' | 'red' | 'amber' | 'grey' | 'gold' =>
  stage === 'ADMITTED' ? 'green' : stage === 'REJECTED' ? 'red' : stage === 'FEE_PAID' || stage === 'SEAT_OFFERED' ? 'gold' : 'amber';

export const AdmissionAcademic: React.FC<{ onExit: () => void }> = ({ onExit }) => {
  const { user, currentBranch } = useAuth();
  const branchId = currentBranch?.id || '';
  const canAdmit = ['ADMIN', 'PRINCIPAL', 'HOD'].includes(user?.role || '');
  const [view, setView] = usePS<'applications' | 'admitted'>(T, 'view', 'applications');
  const shownView = canAdmit ? view : 'admitted';
  const [options, setOptions] = useState<OptionsRes>({ classes: [], sections: [], batches: [] });

  useEffect(() => {
    apiFetch<OptionsRes>(`/students/options/classes-batches?branch_id=${branchId}`)
      .then(setOptions)
      .catch(() => setOptions({ classes: [], sections: [], batches: [] }));
  }, [branchId]);

  return (
    <div className="space-y-5 max-w-7xl mx-auto">
      <PageHead
        title="Admission"
        sub={`${currentBranch?.name || 'Campus'} · ${shownView === 'applications' ? 'applicants from enquiry to admission' : 'enrolled students by admission intake'}`}
        onBack={onExit}
      />
      {canAdmit && (
        <div className="flex gap-2">
          <Chip active={shownView === 'applications'} onClick={() => setView('applications')}>Applications</Chip>
          <Chip active={shownView === 'admitted'} onClick={() => setView('admitted')}>Admitted students</Chip>
        </div>
      )}
      {shownView === 'applications' ? (
        <ApplicationsView branchId={branchId} options={options} />
      ) : (
        <AdmittedView branchId={branchId} options={options} canAdmit={canAdmit} />
      )}
    </div>
  );
};

const ErrorBox: React.FC<{ text: string; onRetry: () => void }> = ({ text, onRetry }) => (
  <Card>
    <div className="py-8 text-center space-y-3">
      <p className="text-sm text-red-700 font-semibold">{text}</p>
      <button onClick={onRetry} className="inline-flex items-center gap-2 px-4 py-2 rounded-xl bg-[#a3161b] text-white text-xs font-bold hover:bg-[#8f1218]">
        <RefreshCw className="w-3.5 h-3.5" /> Try again
      </button>
    </div>
  </Card>
);

const ApplicationsView: React.FC<{ branchId: string; options: OptionsRes }> = ({ branchId, options }) => {
  const [apps, setApps] = useState<Application[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [stage, setStage] = usePS<string>(T, 'stage', 'OPEN');
  const [q, setQ] = useState('');
  const [openId, setOpenId] = useState<string | null>(null);
  const [adding, setAdding] = useState(false);

  const loadLatest = useLatestRequest();
  const load = useCallback(async () => {
    const isCurrent = loadLatest();
    setLoading(true);
    setError(null);
    try {
      const res = await apiFetch<{ applications: Application[] }>(`/admissions?branch_id=${branchId}`);
      if (!isCurrent()) return;
      setApps(res.applications || []);
    } catch (e: any) {
      if (isCurrent()) setError(e?.message || 'Failed to load applications.');
    } finally {
      if (isCurrent()) setLoading(false);
    }
  }, [branchId, loadLatest]);

  useEffect(() => {
    load();
  }, [load]);

  const count = (key: string) => (key === 'OPEN' ? apps.filter((a) => OPEN_STAGES.includes(a.stage)).length : apps.filter((a) => a.stage === key).length);
  const shown = useMemo(
    () =>
      apps.filter(
        (a) =>
          (stage === 'All' || (stage === 'OPEN' ? OPEN_STAGES.includes(a.stage) : a.stage === stage)) &&
          (!q || `${a.name} ${a.parent_name} ${a.parent_phone}`.toLowerCase().includes(q.toLowerCase()))
      ),
    [apps, stage, q]
  );
  const opened = apps.find((a) => a.id === openId) || null;
  const replace = (a: Application) => setApps((list) => list.map((x) => (x.id === a.id ? a : x)));

  if (error) return <ErrorBox text={error} onRetry={load} />;

  return (
    <>
      <div className="grid grid-cols-2 md:grid-cols-5 gap-3">
        <StatCard label="In progress" value={count('OPEN')} tone="slate" />
        <StatCard label="New enquiries" value={count('ENQUIRY')} tone="gold" />
        <StatCard label="Seat offered" value={count('SEAT_OFFERED')} tone="gold" />
        <StatCard label="Fee paid" value={count('FEE_PAID')} tone="green" />
        <StatCard label="Admitted" value={count('ADMITTED')} tone="green" />
      </div>

      <div className="flex flex-wrap items-center gap-2">
        <Chip active={stage === 'OPEN'} onClick={() => setStage('OPEN')}>In progress ({count('OPEN')})</Chip>
        {STAGES.map((s) => (
          <Chip key={s.key} active={stage === s.key} onClick={() => setStage(s.key)}>
            {s.label} ({count(s.key)})
          </Chip>
        ))}
        <Chip active={stage === 'All'} onClick={() => setStage('All')}>All ({apps.length})</Chip>
      </div>
      <div className="flex flex-wrap items-center gap-2">
        <label className="relative">
          <Search className="w-3.5 h-3.5 absolute left-2.5 top-2.5 text-slate-500" />
          <input value={q} onChange={(e) => setQ(e.target.value)} placeholder="Search applicant or parent" className="pl-8 pr-3 py-2 text-xs bg-white border border-[#ded9cf] rounded-xl w-56 outline-none" />
        </label>
        <button onClick={() => setAdding(true)} className="ml-auto inline-flex items-center gap-1.5 px-4 py-2 rounded-xl bg-[#a3161b] text-white text-xs font-bold hover:bg-[#8f1218]">
          <Plus className="w-3.5 h-3.5" />New enquiry
        </button>
      </div>

      <Card className="!p-0 overflow-hidden">
        {loading ? (
          <p className="text-center text-sm text-slate-500 py-8">Loading applications…</p>
        ) : shown.length === 0 ? (
          <Empty text={apps.length === 0 ? 'No applications yet. Add the first enquiry.' : 'No applications match this filter.'} />
        ) : (
          <ul>
            {shown.map((a) => (
              <li key={a.id}>
                <button onClick={() => setOpenId(a.id)} className="w-full text-left flex items-center gap-3 px-4 py-3 border-t first:border-t-0 border-[#f3ede6] hover:bg-[#fff8f4]">
                  <Avatar name={a.name} pid={a.id} size={34} />
                  <span className="flex-1 min-w-0">
                    <b className="block text-[13px] text-slate-900 truncate">{a.name}</b>
                    <span className="block text-[11px] text-slate-500 truncate">
                      {TYPE_LABEL[a.admission_type] || a.admission_type}
                      {a.sslc_result ? ` · SSLC ${a.sslc_result}` : ''} · Parent {a.parent_name} ({a.parent_phone})
                    </span>
                  </span>
                  <Pill tone={stageTone(a.stage)}>{STAGE_LABEL[a.stage] || a.stage}</Pill>
                </button>
              </li>
            ))}
          </ul>
        )}
      </Card>

      {adding && (
        <ApplicationFormModal
          onClose={() => setAdding(false)}
          onSaved={(a) => {
            setAdding(false);
            setApps((list) => [a, ...list]);
            setStage('OPEN');
          }}
        />
      )}
      {opened && (
        <ApplicationModal
          app={opened}
          options={options}
          onClose={() => setOpenId(null)}
          onChanged={replace}
          onDeleted={(id) => {
            setOpenId(null);
            setApps((list) => list.filter((x) => x.id !== id));
          }}
        />
      )}
    </>
  );
};

const ApplicationFormModal: React.FC<{ onClose: () => void; onSaved: (a: Application) => void }> = ({ onClose, onSaved }) => {
  const [f, setF] = useState({
    name: '',
    gender: 'MALE',
    phone: '',
    parent_name: '',
    parent_phone: '',
    sslc_result: '',
    previous_school: '',
    admission_type: '1ST_PU',
    stream: '',
    wants_hostel: false,
    note: '',
  });
  const [err, setErr] = useState('');
  const [busy, setBusy] = useState(false);
  const set = (k: keyof typeof f) => (e: React.ChangeEvent<HTMLInputElement | HTMLSelectElement | HTMLTextAreaElement>) =>
    setF((p) => ({ ...p, [k]: e.target.type === 'checkbox' ? (e.target as HTMLInputElement).checked : e.target.value }));
  const ok = f.name.trim() && f.parent_name.trim() && f.parent_phone.trim();
  const inp = 'w-full bg-slate-50 border border-slate-200 rounded-xl px-3 py-2.5 text-xs outline-none';

  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!ok) return;
    setBusy(true);
    setErr('');
    try {
      const res = await apiFetch<{ application: Application }>('/admissions', { method: 'POST', body: JSON.stringify(f) });
      showToast('Enquiry saved.', 'success');
      onSaved(res.application);
    } catch (e: any) {
      setErr(e?.message || 'Failed to save the enquiry.');
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="fixed inset-0 z-[70] bg-black/45 flex items-end sm:items-center justify-center p-0 sm:p-4" onClick={onClose}>
      <form className="bg-white w-full sm:max-w-md rounded-t-3xl sm:rounded-3xl p-5 space-y-3 max-h-[92vh] overflow-y-auto" onClick={(e) => e.stopPropagation()} onSubmit={submit}>
        <div className="flex items-center justify-between">
          <h3 className="font-bold text-slate-900">New enquiry</h3>
          <button type="button" onClick={onClose} aria-label="Close"><X className="w-4 h-4 text-slate-500" /></button>
        </div>
        {err && <p className="text-xs text-red-600 font-semibold">{err}</p>}
        <input className={inp} placeholder="Applicant name *" value={f.name} onChange={set('name')} />
        <div className="grid grid-cols-2 gap-2">
          <input className={inp} placeholder="Parent name *" value={f.parent_name} onChange={set('parent_name')} />
          <input className={inp} placeholder="Parent mobile *" inputMode="tel" value={f.parent_phone} onChange={set('parent_phone')} />
        </div>
        <div className="grid grid-cols-2 gap-2">
          <input className={inp} placeholder="Applicant mobile" inputMode="tel" value={f.phone} onChange={set('phone')} />
          <select className={inp} value={f.gender} onChange={set('gender')}>
            <option value="MALE">Male</option>
            <option value="FEMALE">Female</option>
          </select>
        </div>
        <div className="grid grid-cols-2 gap-2">
          <input className={inp} placeholder="SSLC %" value={f.sslc_result} onChange={set('sslc_result')} />
          <select className={inp} value={f.admission_type} onChange={set('admission_type')}>
            {ADMISSION_TYPES.map((t) => <option key={t.key} value={t.key}>{t.label}</option>)}
          </select>
        </div>
        <div className="grid grid-cols-2 gap-2">
          <input className={inp} placeholder="Previous school" value={f.previous_school} onChange={set('previous_school')} />
          <input className={inp} placeholder="Stream (e.g. PCMB)" value={f.stream} onChange={set('stream')} />
        </div>
        <textarea className={inp} rows={2} placeholder="Note" value={f.note} onChange={set('note')} />
        <label className="flex items-center gap-2 text-xs text-slate-700">
          <input type="checkbox" checked={f.wants_hostel} onChange={set('wants_hostel')} className="accent-[#a3161b]" />
          Hostel needed
        </label>
        <button disabled={!ok || busy} className="w-full py-2.5 rounded-xl bg-[#a3161b] disabled:bg-slate-300 text-white text-xs font-bold">
          {busy ? 'Saving…' : 'Save enquiry'}
        </button>
      </form>
    </div>
  );
};

const ApplicationModal: React.FC<{
  app: Application;
  options: OptionsRes;
  onClose: () => void;
  onChanged: (a: Application) => void;
  onDeleted: (id: string) => void;
}> = ({ app, options, onClose, onChanged, onDeleted }) => {
  const [note, setNote] = useState(app.note || '');
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState('');
  const [admitting, setAdmitting] = useState(false);
  const admitted = app.stage === 'ADMITTED';
  const rejected = app.stage === 'REJECTED';
  const nextStage = OPEN_STAGES[OPEN_STAGES.indexOf(app.stage) + 1];

  const patch = async (body: Record<string, unknown>, done: string) => {
    setBusy(true);
    setErr('');
    try {
      const res = await apiFetch<{ application: Application }>(`/admissions/${app.id}`, { method: 'PATCH', body: JSON.stringify(body) });
      onChanged(res.application);
      showToast(done, 'success');
    } catch (e: any) {
      setErr(e?.message || 'Could not save the change.');
    } finally {
      setBusy(false);
    }
  };

  const remove = async () => {
    if (!window.confirm(`Delete the application of ${app.name}? This cannot be undone.`)) return;
    setBusy(true);
    setErr('');
    try {
      await apiFetch(`/admissions/${app.id}`, { method: 'DELETE' });
      showToast('Application deleted.', 'success');
      onDeleted(app.id);
    } catch (e: any) {
      setErr(e?.message || 'Could not delete the application.');
      setBusy(false);
    }
  };

  if (admitting) {
    return <AdmitApplicantModal app={app} options={options} onClose={() => setAdmitting(false)} onAdmitted={(a) => { setAdmitting(false); onChanged(a); }} />;
  }

  const btn = 'px-3 py-2 rounded-xl text-xs font-bold disabled:opacity-50';
  return (
    <div className="fixed inset-0 z-[70] bg-black/45 flex items-end sm:items-center justify-center p-0 sm:p-4" onClick={onClose}>
      <div className="bg-white w-full sm:max-w-md rounded-t-3xl sm:rounded-3xl p-5 space-y-4 max-h-[92vh] overflow-y-auto" onClick={(e) => e.stopPropagation()}>
        <div className="flex items-start gap-3">
          <Avatar name={app.name} pid={app.id} size={56} />
          <div className="flex-1 min-w-0">
            <h3 className="font-bold text-lg text-slate-900 font-heading truncate">{app.name}</h3>
            <p className="text-xs text-slate-500 mb-1">{TYPE_LABEL[app.admission_type] || app.admission_type}{app.stream ? ` · ${app.stream}` : ''}</p>
            <Pill tone={stageTone(app.stage)}>{STAGE_LABEL[app.stage] || app.stage}</Pill>
          </div>
          <button onClick={onClose} aria-label="Close"><X className="w-4 h-4 text-slate-500" /></button>
        </div>

        <dl className="grid grid-cols-2 gap-x-4 gap-y-2 text-xs">
          {[
            ['Parent', app.parent_name],
            ['Parent phone', app.parent_phone],
            ['Applicant phone', app.phone || '-'],
            ['Gender', app.gender ? app.gender.charAt(0) + app.gender.slice(1).toLowerCase() : '-'],
            ['SSLC result', app.sslc_result || '-'],
            ['Previous school', app.previous_school || '-'],
            ['Hostel', app.wants_hostel ? 'Needed' : 'Day scholar'],
            ['Enquiry on', app.created_at ? new Date(app.created_at).toLocaleDateString() : '-'],
          ].map(([k, v]) => (
            <div key={k}>
              <dt className="text-slate-500">{k}</dt>
              <dd className="font-semibold text-slate-800 break-words">{v}</dd>
            </div>
          ))}
        </dl>

        {err && <p className="text-xs text-red-600 font-semibold">{err}</p>}

        {!admitted && (
          <div className="space-y-2">
            <p className="text-[11px] font-bold text-slate-500 uppercase tracking-wide">Stage</p>
            <select
              disabled={busy}
              value={app.stage}
              onChange={(e) => patch({ stage: e.target.value }, `Moved to ${STAGE_LABEL[e.target.value]}.`)}
              className="w-full bg-slate-50 border border-slate-200 rounded-xl px-3 py-2.5 text-xs outline-none"
            >
              {STAGES.filter((s) => s.key !== 'ADMITTED').map((s) => <option key={s.key} value={s.key}>{s.label}</option>)}
            </select>
            <div className="flex flex-wrap gap-2">
              {nextStage && (
                <button disabled={busy} onClick={() => patch({ stage: nextStage }, `Moved to ${STAGE_LABEL[nextStage]}.`)} className={`${btn} bg-slate-900 text-white`}>
                  Move to {STAGE_LABEL[nextStage]}
                </button>
              )}
              {!rejected && (
                <button disabled={busy} onClick={() => setAdmitting(true)} className={`${btn} bg-[#a3161b] text-white`}>
                  Admit as student
                </button>
              )}
              {!rejected && (
                <button disabled={busy} onClick={() => patch({ stage: 'REJECTED' }, 'Application rejected.')} className={`${btn} bg-red-50 text-red-700`}>
                  Reject
                </button>
              )}
              <button disabled={busy} onClick={remove} className={`${btn} bg-slate-100 text-slate-700`}>Delete</button>
            </div>
          </div>
        )}
        {admitted && <p className="text-xs text-emerald-700 font-semibold">Admitted. The student record is in Admitted students.</p>}

        <div className="space-y-2">
          <p className="text-[11px] font-bold text-slate-500 uppercase tracking-wide">Note</p>
          <textarea value={note} onChange={(e) => setNote(e.target.value)} rows={2} className="w-full bg-slate-50 border border-slate-200 rounded-xl px-3 py-2.5 text-xs outline-none" />
          <button disabled={busy || note === (app.note || '')} onClick={() => patch({ note }, 'Note saved.')} className={`${btn} bg-slate-900 text-white`}>
            Save note
          </button>
        </div>
      </div>
    </div>
  );
};

const PlacementFields: React.FC<{
  options: OptionsRes;
  classId: string;
  sectionId: string;
  batchId: string;
  setClassId: (v: string) => void;
  setSectionId: (v: string) => void;
  setBatchId: (v: string) => void;
  inp: string;
}> = ({ options, classId, sectionId, batchId, setClassId, setSectionId, setBatchId, inp }) => {
  const classSections = useMemo(() => options.sections.filter((s) => s.class_ref_id === classId), [options.sections, classId]);
  useEffect(() => {
    if (classSections.length > 0 && !classSections.some((s) => s.id === sectionId)) setSectionId(classSections[0].id);
    else if (classSections.length === 0 && sectionId) setSectionId('');
  }, [classSections, sectionId, setSectionId]);
  return (
    <div className="grid grid-cols-3 gap-2">
      <select className={inp} value={classId} onChange={(e) => setClassId(e.target.value)} aria-label="Class">
        {options.classes.length === 0 && <option value="">No classes</option>}
        {options.classes.map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}
      </select>
      <select className={inp} value={sectionId} onChange={(e) => setSectionId(e.target.value)} aria-label="Section">
        {classSections.length === 0 && <option value="">No sections</option>}
        {classSections.map((s) => <option key={s.id} value={s.id}>Sec {s.name}</option>)}
      </select>
      <select className={inp} value={batchId} onChange={(e) => setBatchId(e.target.value)} aria-label="Batch">
        {options.batches.length === 0 && <option value="">No batches</option>}
        {options.batches.map((b) => <option key={b.id} value={b.id}>{b.name}</option>)}
      </select>
    </div>
  );
};

const AdmitApplicantModal: React.FC<{
  app: Application;
  options: OptionsRes;
  onClose: () => void;
  onAdmitted: (a: Application) => void;
}> = ({ app, options, onClose, onAdmitted }) => {
  const [regNo, setRegNo] = useState('');
  const [classId, setClassId] = useState(options.classes[0]?.id || '');
  const [sectionId, setSectionId] = useState('');
  const [batchId, setBatchId] = useState(options.batches[0]?.id || '');
  const [err, setErr] = useState('');
  const [busy, setBusy] = useState(false);
  const inp = 'w-full bg-slate-50 border border-slate-200 rounded-xl px-3 py-2.5 text-xs outline-none';
  const ok = regNo.trim() && classId && sectionId && batchId;

  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!ok) return;
    setBusy(true);
    setErr('');
    try {
      const res = await apiFetch<any>(`/admissions/${app.id}/admit`, {
        method: 'POST',
        body: JSON.stringify({ register_number: regNo.trim(), class_id: classId, section_id: sectionId, batch_id: batchId }),
      });
      showToast(
        res.temporaryPassword ? `${app.name} admitted. Login: ${res.username} / ${res.temporaryPassword}` : `${app.name} admitted.`,
        'success'
      );
      onAdmitted(res.application);
    } catch (e: any) {
      setErr(e?.message || 'Failed to admit the applicant.');
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="fixed inset-0 z-[70] bg-black/45 flex items-end sm:items-center justify-center p-0 sm:p-4" onClick={onClose}>
      <form className="bg-white w-full sm:max-w-md rounded-t-3xl sm:rounded-3xl p-5 space-y-3" onClick={(e) => e.stopPropagation()} onSubmit={submit}>
        <div className="flex items-center justify-between">
          <h3 className="font-bold text-slate-900">Admit {app.name}</h3>
          <button type="button" onClick={onClose} aria-label="Close"><X className="w-4 h-4 text-slate-500" /></button>
        </div>
        <p className="text-xs text-slate-500">Creates the student record and login from this application. Choose where the student will study.</p>
        {err && <p className="text-xs text-red-600 font-semibold">{err}</p>}
        <input className={inp} placeholder="Register / Roll number *" value={regNo} onChange={(e) => setRegNo(e.target.value)} />
        <PlacementFields options={options} classId={classId} sectionId={sectionId} batchId={batchId} setClassId={setClassId} setSectionId={setSectionId} setBatchId={setBatchId} inp={inp} />
        <button disabled={!ok || busy} className="w-full py-2.5 rounded-xl bg-[#a3161b] disabled:bg-slate-300 text-white text-xs font-bold">
          {busy ? 'Admitting…' : 'Admit student'}
        </button>
      </form>
    </div>
  );
};

const AdmittedView: React.FC<{ branchId: string; options: OptionsRes; canAdmit: boolean }> = ({ branchId, options, canAdmit }) => {
  const [students, setStudents] = useState<ApiStudent[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const [admType, setAdmType] = usePS<string>(T, 'type', 'All');
  const [q, setQ] = useState('');
  const [openId, setOpenId] = useState<string | null>(null);
  const [detail, setDetail] = useState<ApiStudentDetail | null>(null);
  const [adding, setAdding] = useState(false);

  const loadDataLatest = useLatestRequest();
  const loadData = useCallback(async () => {
    const isCurrent = loadDataLatest();
    setLoading(true);
    setError(null);
    try {
      const stuRes = await apiFetch<{ students: ApiStudent[] }>(`/students?branch_id=${branchId}`);
      if (!isCurrent()) return;
      setStudents(stuRes.students || []);
    } catch (e: any) {
      if (isCurrent()) setError(e?.message || 'Failed to load admission records.');
    } finally {
      if (isCurrent()) setLoading(false);
    }
  }, [branchId, loadDataLatest]);

  useEffect(() => {
    loadData();
  }, [loadData]);

  useEffect(() => {
    if (!openId) {
      setDetail(null);
      return;
    }
    apiFetch<{ profile: ApiStudentDetail }>(`/students/${openId}`)
      .then((r) => setDetail(r.profile))
      .catch(() => setDetail(null));
  }, [openId]);

  const shown = useMemo(
    () =>
      students.filter(
        (s) =>
          (admType === 'All' || s.admission_type === admType) &&
          (!q || `${s.name} ${s.register_number} ${s.class_name} ${s.batch_name}`.toLowerCase().includes(q.toLowerCase()))
      ),
    [students, admType, q]
  );

  const countByType = (t: string) => students.filter((s) => s.admission_type === t).length;
  const hosteliteCount = students.filter((s) => s.residence_status === 'RESIDENT').length;

  return (
    <>
      {error ? (
        <ErrorBox text={error} onRetry={loadData} />
      ) : (
        <>
          <div className="grid grid-cols-2 md:grid-cols-5 gap-3">
            <StatCard label="Total admitted" value={students.length} tone="slate" />
            <StatCard label="1st PU" value={countByType('1ST_PU')} tone="gold" />
            <StatCard label="2nd PU" value={countByType('2ND_PU')} tone="gold" />
            <StatCard label="Long Term" value={countByType('LONG_TERM')} tone="green" />
            <StatCard label="Hostel residents" value={hosteliteCount} />
          </div>

          <div className="flex flex-wrap items-center gap-2">
            <Chip active={admType === 'All'} onClick={() => setAdmType('All')}>All ({students.length})</Chip>
            {ADMISSION_TYPES.map((t) => (
              <Chip key={t.key} active={admType === t.key} onClick={() => setAdmType(t.key)}>
                {t.label} ({countByType(t.key)})
              </Chip>
            ))}
          </div>
          <div className="flex flex-wrap items-center gap-2">
            <label className="relative">
              <Search className="w-3.5 h-3.5 absolute left-2.5 top-2.5 text-slate-500" />
              <input value={q} onChange={(e) => setQ(e.target.value)} placeholder="Search name or roll no" className="pl-8 pr-3 py-2 text-xs bg-white border border-[#ded9cf] rounded-xl w-52 outline-none" />
            </label>
            {canAdmit && (
              <button onClick={() => setAdding(true)} className="ml-auto inline-flex items-center gap-1.5 px-4 py-2 rounded-xl bg-[#a3161b] text-white text-xs font-bold hover:bg-[#8f1218]">
                <Plus className="w-3.5 h-3.5" />Direct admission
              </button>
            )}
          </div>

          <Card className="!p-0 overflow-hidden">
            {loading ? (
              <p className="text-center text-sm text-slate-500 py-8">Loading admissions…</p>
            ) : shown.length === 0 ? (
              <Empty text="No admitted students match this filter." />
            ) : (
              <div className="overflow-x-auto">
                <table className="w-full min-w-[680px] text-sm">
                  <thead>
                    <tr className="bg-[#f6efe6] text-[11px] text-slate-600 text-left">
                      <th className="py-2.5 px-4">Student</th>
                      <th>Register No</th>
                      <th>Class · Batch</th>
                      <th>Intake</th>
                      <th>Residence</th>
                      <th>Status</th>
                    </tr>
                  </thead>
                  <tbody>
                    {shown.slice(0, 100).map((s) => (
                      <tr key={s.id} onClick={() => setOpenId(s.id)} className="border-t border-[#f3ede6] cursor-pointer hover:bg-[#fff8f4]">
                        <td className="py-2 px-4">
                          <span className="inline-flex items-center gap-2.5">
                            <Avatar name={s.name} src={s.photo_url || undefined} pid={s.id} size={34} />
                            <span>
                              <b className="block text-[13px] text-slate-900">{s.name}</b>
                              <span className="text-[11px] text-slate-500">{s.phone || 'No phone'}</span>
                            </span>
                          </span>
                        </td>
                        <td className="text-slate-600 text-xs">{s.register_number}</td>
                        <td className="text-xs text-slate-700">{s.class_name} - {s.section_name} · {s.batch_name}</td>
                        <td className="text-xs">{TYPE_LABEL[s.admission_type] || s.admission_type}</td>
                        <td className="text-xs text-slate-600">{s.residence_status === 'RESIDENT' ? 'Hostel' : 'Day Scholar'}</td>
                        <td><Pill tone={s.is_active === 1 ? 'green' : 'grey'}>{s.is_active === 1 ? 'Admitted' : 'Inactive'}</Pill></td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </Card>
        </>
      )}

      {openId && detail && (
        <div className="fixed inset-0 z-[70] bg-black/45 flex items-end sm:items-center justify-center p-0 sm:p-4" onClick={() => setOpenId(null)}>
          <div className="bg-white w-full sm:max-w-md rounded-t-3xl sm:rounded-3xl p-5 space-y-4 max-h-[88vh] overflow-y-auto" onClick={(e) => e.stopPropagation()}>
            <div className="flex items-start gap-3">
              <Avatar name={detail.name} src={detail.photo_url || undefined} pid={detail.id} size={64} />
              <div className="flex-1">
                <h3 className="font-bold text-lg text-slate-900 font-heading">{detail.name}</h3>
                <p className="text-xs text-slate-500">{detail.register_number} · {detail.class_name} - {detail.section_name}</p>
                <Pill tone={detail.is_active === 1 ? 'green' : 'grey'}>{detail.is_active === 1 ? 'Admitted' : 'Inactive'}</Pill>
              </div>
              <button onClick={() => setOpenId(null)} aria-label="Close"><X className="w-4 h-4 text-slate-500" /></button>
            </div>
            <dl className="grid grid-cols-2 gap-x-4 gap-y-2 text-xs">
              {[
                ['Parent', detail.parent_name],
                ['Parent phone', detail.parent_phone],
                ['Intake', TYPE_LABEL[detail.admission_type] || detail.admission_type],
                ['Batch', detail.batch_name],
                ['SSLC result', detail.sslc_result || '-'],
                ['Residence', detail.residence_status === 'RESIDENT' ? 'Hostel Resident' : 'Day Scholar'],
              ].map(([k, v]) => (
                <div key={k}>
                  <dt className="text-slate-500">{k}</dt>
                  <dd className="font-semibold text-slate-800">{v}</dd>
                </div>
              ))}
            </dl>
          </div>
        </div>
      )}

      {adding && (
        <AdmitStudentModal
          branchId={branchId}
          options={options}
          onClose={() => setAdding(false)}
          onSaved={() => {
            setAdding(false);
            loadData();
          }}
        />
      )}
    </>
  );
};

const AdmitStudentModal: React.FC<{
  branchId: string;
  options: OptionsRes;
  onClose: () => void;
  onSaved: () => void;
}> = ({ branchId, options, onClose, onSaved }) => {
  const [name, setName] = useState('');
  const [regNo, setRegNo] = useState('');
  const [parentName, setParentName] = useState('');
  const [parentPhone, setParentPhone] = useState('');
  const [sslc, setSslc] = useState('');
  const [admType, setAdmType] = useState<'1ST_PU' | '2ND_PU' | 'LONG_TERM'>('1ST_PU');
  const [classId, setClassId] = useState(options.classes[0]?.id || '');
  const [sectionId, setSectionId] = useState('');
  const [batchId, setBatchId] = useState(options.batches[0]?.id || '');
  const [gender, setGender] = useState('MALE');
  const [hostel, setHostel] = useState(false);
  const [err, setErr] = useState('');
  const [busy, setBusy] = useState(false);

  const inp = 'w-full bg-slate-50 border border-slate-200 rounded-xl px-3 py-2.5 text-xs outline-none';
  const ok = name.trim() && regNo.trim() && parentName.trim() && parentPhone.trim() && classId && sectionId && batchId;

  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!ok) return;
    setBusy(true);
    setErr('');
    try {
      const res = await apiFetch<any>('/students', {
        method: 'POST',
        body: JSON.stringify({
          branch_id: branchId || undefined,
          name: name.trim(),
          register_number: regNo.trim(),
          parent_name: parentName.trim(),
          parent_phone: parentPhone.trim(),
          sslc_result: sslc.trim() || undefined,
          admission_type: admType,
          class_id: classId,
          section_id: sectionId,
          batch_id: batchId,
          gender,
          residence_status: hostel ? 'RESIDENT' : 'NON_RESIDENT',
          is_hostelite: hostel,
        }),
      });
      showToast(
        res.temporaryPassword
          ? `Student admitted. Login: ${res.username} / ${res.temporaryPassword}`
          : 'Student admitted successfully.',
        'success'
      );
      onSaved();
    } catch (e: any) {
      setErr(e?.message || 'Failed to admit student.');
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="fixed inset-0 z-[70] bg-black/45 flex items-center justify-center p-4" onClick={onClose}>
      <form className="bg-white rounded-3xl w-full max-w-md p-5 space-y-3" onClick={(e) => e.stopPropagation()} onSubmit={submit}>
        <div className="flex items-center justify-between">
          <h3 className="font-bold text-slate-900">Direct admission</h3>
          <button type="button" onClick={onClose} aria-label="Close"><X className="w-4 h-4 text-slate-500" /></button>
        </div>
        {err && <p className="text-xs text-red-600 font-semibold">{err}</p>}
        <input className={inp} placeholder="Student name *" value={name} onChange={(e) => setName(e.target.value)} />
        <input className={inp} placeholder="Register / Roll number *" value={regNo} onChange={(e) => setRegNo(e.target.value)} />
        <div className="grid grid-cols-2 gap-2">
          <input className={inp} placeholder="Parent name *" value={parentName} onChange={(e) => setParentName(e.target.value)} />
          <input className={inp} placeholder="Parent mobile *" inputMode="tel" value={parentPhone} onChange={(e) => setParentPhone(e.target.value)} />
        </div>
        <div className="grid grid-cols-2 gap-2">
          <input className={inp} placeholder="SSLC %" value={sslc} onChange={(e) => setSslc(e.target.value)} />
          <select className={inp} value={admType} onChange={(e) => setAdmType(e.target.value as any)}>
            {ADMISSION_TYPES.map((t) => <option key={t.key} value={t.key}>{t.label}</option>)}
          </select>
        </div>
        <PlacementFields options={options} classId={classId} sectionId={sectionId} batchId={batchId} setClassId={setClassId} setSectionId={setSectionId} setBatchId={setBatchId} inp={inp} />
        <div className="grid grid-cols-2 gap-2 items-center">
          <select className={inp} value={gender} onChange={(e) => setGender(e.target.value)}>
            <option value="MALE">Male</option>
            <option value="FEMALE">Female</option>
          </select>
          <label className="flex items-center gap-2 text-xs text-slate-700 px-2">
            <input type="checkbox" checked={hostel} onChange={(e) => setHostel(e.target.checked)} className="accent-[#a3161b]" />
            Hostel needed
          </label>
        </div>
        <button disabled={!ok || busy} className="w-full py-2.5 rounded-xl bg-[#a3161b] disabled:bg-slate-300 text-white text-xs font-bold">
          {busy ? 'Admitting…' : 'Admit student'}
        </button>
      </form>
    </div>
  );
};
