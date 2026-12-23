import React, { useState } from 'react';
import { Plus, X } from 'lucide-react';
import { ALL_DEPTS, NewStaff, SubjectName, TEACHING_SUBJECTS, STREAM_LABEL, addSection, addStaff, addStudent, allSections, getStaff, getStandards, Staff, Student } from './sampleData';
import { NumberInput } from '../components/NumberInput';
import { DateInput } from '../components/DateInput';

const input = 'w-full px-3 py-2 rounded-xl border border-[#ded9cf] bg-white text-sm text-slate-900 outline-none focus:border-[#a3161b]';

export const AddButton: React.FC<{ label: string; onClick: () => void }> = ({ label, onClick }) => (
  <button type="button" onClick={onClick} className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-xl bg-[#a3161b] text-white text-xs font-semibold hover:bg-[#8f1218] transition">
    <Plus className="w-3.5 h-3.5" /> {label}
  </button>
);

const Modal: React.FC<{ title: string; onClose: () => void; onSubmit: () => void; submitLabel: string; error?: string; children: React.ReactNode }> = ({ title, onClose, onSubmit, submitLabel, error, children }) => (
  <div className="fixed inset-0 z-[70] bg-slate-900/50 flex items-center justify-center p-4" onClick={onClose}>
    <form onClick={(e) => e.stopPropagation()} onSubmit={(e) => { e.preventDefault(); onSubmit(); }} className="bg-white rounded-3xl shadow-2xl w-full max-w-xl max-h-[90vh] flex flex-col">
      <div className="flex items-center justify-between px-5 py-4 border-b border-[#f0ebe4]">
        <h3 className="text-base font-bold font-heading text-slate-900">{title}</h3>
        <button type="button" onClick={onClose} aria-label="Close" className="p-1.5 rounded-lg text-slate-500 hover:bg-slate-100"><X className="w-4 h-4" /></button>
      </div>
      <div className="p-5 overflow-y-auto grid grid-cols-1 sm:grid-cols-2 gap-3">{children}</div>
      <div className="px-5 py-4 border-t border-[#f0ebe4] flex items-center justify-between gap-3">
        <p className="text-xs text-red-600 min-h-4">{error}</p>
        <div className="flex gap-2">
          <button type="button" onClick={onClose} className="px-4 py-2 rounded-xl border border-[#ded9cf] text-sm font-semibold text-slate-700">Cancel</button>
          <button type="submit" className="px-4 py-2 rounded-xl bg-[#a3161b] text-white text-sm font-semibold hover:bg-[#8f1218]">{submitLabel}</button>
        </div>
      </div>
    </form>
  </div>
);

const F: React.FC<{ label: string; wide?: boolean; children: React.ReactNode }> = ({ label, wide, children }) => (
  <label className={`block ${wide ? 'sm:col-span-2' : ''}`}><span className="block text-xs font-semibold text-slate-600 mb-1">{label}</span>{children}</label>
);

// ---------- staff ----------
export const AddStaffModal: React.FC<{ dept?: SubjectName; onClose: () => void; onAdded?: (s: Staff) => void }> = ({ dept, onClose, onAdded }) => {
  const [f, setF] = useState<NewStaff>({ name: '', gender: 'Male', role: 'Teacher', designation: '', subject: dept || 'Physics', mobile: '', email: '', empId: '', qualification: '', experience: 0, region: '', joined: '' });
  const [err, setErr] = useState('');
  const set = <K extends keyof NewStaff>(k: K, v: NewStaff[K]) => setF((x) => ({ ...x, [k]: v }));
  const submit = () => {
    if (!f.name.trim()) return setErr('Enter the staff member\'s name.');
    const subject = f.role === 'Non-Teaching' && f.subject !== 'Administration' && !ALL_DEPTS.includes(f.subject) ? 'Administration' : f.subject;
    const designation = f.designation.trim() || (f.role === 'HOD' ? `HOD - ${subject}` : f.role === 'Teacher' ? `Lecturer - ${subject}` : 'Non-teaching staff');
    const added = addStaff({ ...f, name: f.name.trim(), subject, designation }); onAdded?.(added); onClose();
  };
  return (
    <Modal title="Add staff" onClose={onClose} onSubmit={submit} submitLabel="Add staff" error={err}>
      <F label="Full name" wide><input className={input} value={f.name} onChange={(e) => set('name', e.target.value)} autoFocus placeholder="e.g. Mrs. Kavya R" /></F>
      <F label="Role"><select className={input} value={f.role} onChange={(e) => set('role', e.target.value as Staff['role'])}><option value="Teacher">Teacher</option><option value="HOD">Head of department</option><option value="Non-Teaching">Non-teaching</option></select></F>
      <F label="Department"><select className={input} value={f.subject} onChange={(e) => set('subject', e.target.value as SubjectName)}>{ALL_DEPTS.map((d) => <option key={d}>{d}</option>)}</select></F>
      <F label="Gender"><select className={input} value={f.gender} onChange={(e) => set('gender', e.target.value as 'Male' | 'Female')}><option>Male</option><option>Female</option></select></F>
      <F label="Designation"><input className={input} value={f.designation} onChange={(e) => set('designation', e.target.value)} placeholder="Senior Lecturer" /></F>
      <F label="Mobile"><input className={input} inputMode="tel" value={f.mobile} onChange={(e) => set('mobile', e.target.value)} /></F>
      <F label="Email"><input className={input} type="email" value={f.email} onChange={(e) => set('email', e.target.value)} /></F>
      <F label="Employee ID"><input className={input} value={f.empId} onChange={(e) => set('empId', e.target.value)} placeholder="Auto if empty" /></F>
      <F label="Qualification"><input className={input} value={f.qualification} onChange={(e) => set('qualification', e.target.value)} /></F>
      <F label="Experience (years)"><NumberInput className={input} type="number" min={0} value={f.experience} onChange={(e) => set('experience', Number(e.target.value) || 0)} /></F>
      <F label="Region"><input className={input} value={f.region} onChange={(e) => set('region', e.target.value)} /></F>
      <F label="Date of joining"><DateInput className={input}  value={f.joined} onChange={(e) => set('joined', e.target.value)} /></F>
    </Modal>
  );
};

// ---------- class (section) ----------
export const AddClassModal: React.FC<{ std?: string; onClose: () => void; onAdded?: (id: string) => void }> = ({ std, onClose, onAdded }) => {
  const [f, setF] = useState({ std: std || '11', stream: 'PCMB', batch: '', code: '', classTeacherId: '' });
  const [err, setErr] = useState('');
  const teachers = getStaff().filter((s) => s.role !== 'Non-Teaching');
  const submit = () => {
    const r = addSection(f);
    if (typeof r === 'string') return setErr(r);
    onAdded?.(r.id); onClose();
  };
  return (
    <Modal title="Add class" onClose={onClose} onSubmit={submit} submitLabel="Add class" error={err}>
      <F label="Standard"><select className={input} value={f.std} onChange={(e) => setF({ ...f, std: e.target.value })}>{getStandards().map((s) => <option key={s.id} value={s.id}>{s.full}</option>)}</select></F>
      <F label="Class (stream)"><select className={input} value={f.stream} onChange={(e) => setF({ ...f, stream: e.target.value })}>{Object.keys(STREAM_LABEL).map((k) => <option key={k} value={k}>{k} - {STREAM_LABEL[k]}</option>)}</select></F>
      <F label="Batch"><input className={input} value={f.batch} onChange={(e) => setF({ ...f, batch: e.target.value })} placeholder="e.g. NEET Foundation" autoFocus /></F>
      <F label="Section name"><input className={input} value={f.code} onChange={(e) => setF({ ...f, code: e.target.value })} placeholder="e.g. FTB" /></F>
      <F label="Class teacher (optional)" wide>
        <select className={input} value={f.classTeacherId} onChange={(e) => setF({ ...f, classTeacherId: e.target.value })}>
          <option value="">Not assigned</option>
          {teachers.map((t) => <option key={t.id} value={t.id}>{t.name} · {t.subject}</option>)}
        </select>
      </F>
    </Modal>
  );
};

// ---------- student ----------
export const AddStudentModal: React.FC<{ sectionId?: string; onClose: () => void; onAdded?: (s: Student) => void }> = ({ sectionId, onClose, onAdded }) => {
  const secs = allSections();
  const [f, setF] = useState({ sectionId: sectionId || secs[0]?.id || '', name: '', roll: '', gender: 'Male' as 'Male' | 'Female', dob: '', blood: 'O+', sslc: 'State', fatherName: '', fatherOccupation: '', phone: '', boarder: false });
  const [err, setErr] = useState('');
  const submit = () => {
    if (!f.sectionId) return setErr('Add a class first, then add students to it.');
    if (!f.name.trim()) return setErr('Enter the student\'s name.');
    const added = addStudent({ ...f, name: f.name.trim() }); onAdded?.(added); onClose();
  };
  return (
    <Modal title="Add student" onClose={onClose} onSubmit={submit} submitLabel="Add student" error={err}>
      <F label="Class" wide>
        <select className={input} value={f.sectionId} onChange={(e) => setF({ ...f, sectionId: e.target.value })} disabled={!!sectionId}>
          {secs.length === 0 && <option value="">No classes yet</option>}
          {secs.map((s) => <option key={s.id} value={s.id}>{s.title} · {s.batch}</option>)}
        </select>
      </F>
      <F label="Student name" wide><input className={input} value={f.name} onChange={(e) => setF({ ...f, name: e.target.value })} autoFocus /></F>
      <F label="Roll / register number"><input className={input} value={f.roll} onChange={(e) => setF({ ...f, roll: e.target.value })} placeholder="Auto if empty" /></F>
      <F label="Gender"><select className={input} value={f.gender} onChange={(e) => setF({ ...f, gender: e.target.value as 'Male' | 'Female' })}><option>Male</option><option>Female</option></select></F>
      <F label="Date of birth"><DateInput className={input}  value={f.dob} onChange={(e) => setF({ ...f, dob: e.target.value })} /></F>
      <F label="Blood group"><select className={input} value={f.blood} onChange={(e) => setF({ ...f, blood: e.target.value })}>{['A+', 'A-', 'B+', 'B-', 'O+', 'O-', 'AB+', 'AB-'].map((b) => <option key={b}>{b}</option>)}</select></F>
      <F label="Father's name"><input className={input} value={f.fatherName} onChange={(e) => setF({ ...f, fatherName: e.target.value })} /></F>
      <F label="Father's occupation"><input className={input} value={f.fatherOccupation} onChange={(e) => setF({ ...f, fatherOccupation: e.target.value })} /></F>
      <F label="Parent mobile"><input className={input} inputMode="tel" value={f.phone} onChange={(e) => setF({ ...f, phone: e.target.value })} /></F>
      <F label="SSLC board"><select className={input} value={f.sslc} onChange={(e) => setF({ ...f, sslc: e.target.value })}><option>State</option><option>CBSE</option><option>ICSE</option></select></F>
      <label className="sm:col-span-2 flex items-center gap-2 text-sm text-slate-700"><input type="checkbox" checked={f.boarder} onChange={(e) => setF({ ...f, boarder: e.target.checked })} /> Stays in the hostel</label>
    </Modal>
  );
};

export { TEACHING_SUBJECTS };
