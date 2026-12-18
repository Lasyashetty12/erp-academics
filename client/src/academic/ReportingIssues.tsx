import React, { useCallback, useEffect, useState } from 'react';
import { Camera, CheckCircle2, ChevronRight, RefreshCw, Send, X } from 'lucide-react';
import { useAuth } from '../context/AuthContext';
import { apiFetch } from '../services/api';
import { showToast } from '../utils/toast';
import { useLatestRequest } from './latest';
import { usePS } from './persist';
import { compressImage } from './store';
import { Avatar, Card, Chip, Empty, PageHead, Pill, TabBar } from './uiPeople';

type Status = 'OPEN' | 'IN_PROGRESS' | 'RESOLVED';

interface Issue {
  id: string;
  title: string;
  category: string;
  description: string;
  location: string;
  photo_url: string | null;
  status: Status;
  reporter_name: string;
  reporter_group: string;
  reporter_detail: string;
  assigned_to_name: string | null;
  is_mine: boolean;
  can_update: boolean;
  can_forward: boolean;
  is_demo: boolean;
  created_at: string;
  resolved_at: string | null;
}

interface IssueStep { id: string; action: string; actor_name: string; to_name: string; note: string; created_at: string }
interface IssueDetails extends Issue { history: IssueStep[] }
interface Person { id: string; name: string; group: string; detail: string }

const GROUPS: Record<string, string> = {
  STUDENT: 'Student',
  PARENT: 'Parent',
  TEACHING: 'Teaching staff',
  NON_TEACHING: 'Non-teaching staff',
  HOSTEL: 'Hostel',
  EXAM: 'Exam department',
  OFFICE: 'College office',
};
const CATEGORIES: Record<string, string> = {
  MAINTENANCE: 'Building repair',
  ELECTRICAL: 'Electrical',
  PLUMBING: 'Water and plumbing',
  FURNITURE: 'Furniture',
  CLEANLINESS: 'Cleaning',
  AV_EQUIPMENT: 'Computers and equipment',
  SUPPLIES: 'Supplies',
  TRANSPORT: 'Transport',
  SECURITY: 'Security',
  OTHER: 'Other',
};
const STEPS: Record<string, string> = {
  REPORTED: 'Reported', FORWARDED: 'Forwarded', OPEN: 'Opened again', IN_PROGRESS: 'Work started', RESOLVED: 'Marked as solved',
};
const REPORT = 'Report an issue';
const REPORTED = 'Reported issues';

const field = 'w-full px-3 py-2.5 rounded-xl border border-[#ded9cf] bg-white text-sm text-slate-900 focus:outline-none focus:border-[#a3161b]';
const mainButton = 'inline-flex items-center justify-center gap-2 px-4 py-2.5 rounded-xl bg-[#a3161b] text-white text-xs font-bold disabled:opacity-50';
const otherButton = 'inline-flex items-center justify-center gap-2 px-4 py-2.5 rounded-xl border border-[#a3161b] text-[#a3161b] text-xs font-bold hover:bg-[#fff6f4] disabled:opacity-50';

const categoryText = (c: string) => CATEGORIES[c] || (c.charAt(0) + c.slice(1).toLowerCase()).replace(/_/g, ' ');
const dateText = (v: string) => new Date(v).toLocaleDateString('en-IN', { day: 'numeric', month: 'short', year: 'numeric' });
const timeText = (v: string) => new Date(v).toLocaleTimeString('en-IN', { hour: 'numeric', minute: '2-digit' });

const StatusPill: React.FC<{ status: Status }> = ({ status }) =>
  status === 'RESOLVED' ? <Pill tone="green">Solved</Pill> : status === 'IN_PROGRESS' ? <Pill tone="amber">In progress</Pill> : <Pill tone="red">Not solved</Pill>;

const Loading: React.FC<{ error: string; onRetry: () => void }> = ({ error, onRetry }) =>
  error ? (
    <div className="py-10 text-center space-y-3">
      <p className="text-sm text-red-700 font-semibold">{error}</p>
      <button onClick={onRetry} className={mainButton}><RefreshCw className="w-3.5 h-3.5" /> Try again</button>
    </div>
  ) : (
    <p className="py-10 text-center text-sm text-slate-500">Loading…</p>
  );

const Labelled: React.FC<{ label: string; children: React.ReactNode; className?: string }> = ({ label, children, className = '' }) => (
  <label className={`block space-y-1.5 ${className}`}>
    <span className="block text-xs font-semibold text-slate-700">{label}</span>
    {children}
  </label>
);

export const ReportingIssues: React.FC<{ onBack: () => void }> = ({ onBack }) => {
  const { user, currentBranch } = useAuth();
  const branchId = currentBranch?.id || '';
  const manager = user?.role === 'ADMIN' || user?.role === 'PRINCIPAL';
  const [tab, setTab] = usePS('floor-issues', 'tab', manager ? REPORTED : REPORT);
  const [openId, setOpenId] = usePS('floor-issues', 'open', '');
  const [issues, setIssues] = useState<Issue[] | null>(null);
  const [error, setError] = useState('');

  const startLoad = useLatestRequest();
  const load = useCallback(async () => {
    const isCurrent = startLoad();
    setError('');
    try {
      const res = await apiFetch<{ issues: Issue[] }>(`/floor-issues?branch_id=${branchId}`);
      if (isCurrent()) setIssues(res.issues);
    } catch (e: any) {
      if (!isCurrent()) return;
      setIssues(null);
      setError(e?.message || 'Could not load the issues.');
    }
  }, [branchId, startLoad]);
  useEffect(() => { load(); }, [load]);

  if (openId) return <IssueView key={openId} id={openId} branchId={branchId} onBack={() => { setOpenId(''); load(); }} />;

  return (
    <div className="space-y-5 max-w-7xl mx-auto">
      <PageHead
        title="Reporting Issues"
        sub={manager ? 'Report an issue, or look after the ones others reported' : 'Tell the college about a problem and follow what happens'}
        onBack={onBack}
        right={<button onClick={load} className={otherButton}><RefreshCw className="w-3.5 h-3.5" /> Refresh</button>}
      />
      <TabBar items={[REPORT, REPORTED]} value={tab} onChange={setTab} />
      {tab === REPORT ? (
        <>
          <ReportForm branchId={branchId} manager={manager} onSaved={load} />
          <Card title="Issues you reported">
            {issues ? <IssueTable issues={issues.filter((i) => i.is_mine)} mine onOpen={setOpenId} empty="You have not reported any issue yet." /> : <Loading error={error} onRetry={load} />}
          </Card>
        </>
      ) : issues ? (
        <ReportedIssues issues={issues.filter((i) => !i.is_mine)} manager={manager} onOpen={setOpenId} />
      ) : (
        <Card><Loading error={error} onRetry={load} /></Card>
      )}
    </div>
  );
};

const ReportedIssues: React.FC<{ issues: Issue[]; manager: boolean; onOpen: (id: string) => void }> = ({ issues, manager, onOpen }) => {
  const [group, setGroup] = usePS('floor-issues', 'group', '');
  const [state, setState] = usePS<'all' | 'open' | 'solved'>('floor-issues', 'state', 'all');
  const inGroup = issues.filter((i) => !group || i.reporter_group === group);
  const solved = inGroup.filter((i) => i.status === 'RESOLVED');
  const open = inGroup.filter((i) => i.status !== 'RESOLVED');
  const shown = state === 'all' ? inGroup : state === 'solved' ? solved : open;
  return (
    <Card>
      <div className="space-y-3 mb-4">
        <div className="flex flex-wrap gap-2" role="group" aria-label="Department">
          <Chip active={!group} onClick={() => setGroup('')}>All departments</Chip>
          {Object.entries(GROUPS).map(([id, label]) => <Chip key={id} active={group === id} onClick={() => setGroup(id)}>{label}</Chip>)}
        </div>
        <div className="flex flex-wrap gap-2" role="group" aria-label="Solved or not">
          <Chip active={state === 'all'} onClick={() => setState('all')}>All ({inGroup.length})</Chip>
          <Chip active={state === 'open'} onClick={() => setState('open')}>Not solved ({open.length})</Chip>
          <Chip active={state === 'solved'} onClick={() => setState('solved')}>Solved ({solved.length})</Chip>
        </div>
      </div>
      <IssueTable issues={shown} onOpen={onOpen}
        empty={issues.length ? 'No issues match these filters.' : manager ? 'No issues reported yet.' : 'No issue has been sent to you.'} />
    </Card>
  );
};

const IssueTable: React.FC<{ issues: Issue[]; mine?: boolean; onOpen: (id: string) => void; empty: string }> = ({ issues, mine, onOpen, empty }) =>
  issues.length === 0 ? (
    <Empty text={empty} />
  ) : (
    <div className="overflow-x-auto">
      <table className={`w-full text-left text-sm ${mine ? 'sm:min-w-[560px]' : 'sm:min-w-[760px]'}`}>
        <thead>
          <tr className="text-xs text-slate-500 border-b border-[#ece4da]">
            {!mine && <th className="py-2 pr-4 font-semibold">Name</th>}
            {!mine && <th className="hidden sm:table-cell py-2 pr-4 font-semibold">Department</th>}
            <th className="py-2 pr-4 font-semibold">Issue</th>
            {mine && <th className="hidden sm:table-cell py-2 pr-4 font-semibold">With</th>}
            <th className="hidden sm:table-cell py-2 pr-4 font-semibold">Date &amp; time</th>
            <th className="py-2 pr-4 font-semibold">Status</th>
            <th className="hidden sm:table-cell py-2"><span className="sr-only">Open</span></th>
          </tr>
        </thead>
        <tbody className="divide-y divide-[#f3ede6]">
          {issues.map((i) => (
            <tr key={i.id} onClick={() => onOpen(i.id)} className="cursor-pointer hover:bg-[#fff6f4] align-middle">
              {!mine && (
                <td className="py-3 pr-4">
                  <span className="flex flex-wrap items-center gap-x-2.5 gap-y-1">
                    <span className="hidden sm:inline-flex"><Avatar name={i.reporter_name} size={34} /></span>
                    <span className="font-semibold text-slate-900">
                      {i.reporter_name}
                      <span className="block sm:hidden text-xs font-normal text-slate-500">{GROUPS[i.reporter_group]}</span>
                    </span>
                    {i.is_demo && <Pill tone="grey">Demo</Pill>}
                  </span>
                </td>
              )}
              {!mine && (
                <td className="hidden sm:table-cell py-3 pr-4">
                  <span className="block text-slate-900">{GROUPS[i.reporter_group] || '-'}</span>
                  <span className="block text-xs text-slate-500">{i.reporter_detail}</span>
                </td>
              )}
              <td className="py-3 pr-4 max-w-[280px]">
                <button onClick={(e) => { e.stopPropagation(); onOpen(i.id); }} className="block w-full text-left font-semibold text-slate-900 sm:truncate">{i.title}</button>
                <span className="block text-xs text-slate-500">{categoryText(i.category)}</span>
                <span className="block sm:hidden text-xs text-slate-500">{dateText(i.created_at)}, {timeText(i.created_at)}</span>
              </td>
              {mine && <td className="hidden sm:table-cell py-3 pr-4 text-slate-700">{i.assigned_to_name || 'College office'}</td>}
              <td className="hidden sm:table-cell py-3 pr-4 whitespace-nowrap">
                <span className="block text-slate-900">{dateText(i.created_at)}</span>
                <span className="block text-xs text-slate-500">{timeText(i.created_at)}</span>
              </td>
              <td className="py-3 sm:pr-4 whitespace-nowrap"><StatusPill status={i.status} /></td>
              <td className="hidden sm:table-cell py-3"><ChevronRight className="w-4 h-4 text-slate-400" /></td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );

/** Choose anyone in the college: pick a department, then search by name. */
const PersonPicker: React.FC<{ branchId: string; value: Person | null; onChange: (p: Person | null) => void }> = ({ branchId, value, onChange }) => {
  const [group, setGroup] = useState('');
  const [search, setSearch] = useState('');
  const [people, setPeople] = useState<Person[] | null>(null);
  const [more, setMore] = useState(false);
  const [error, setError] = useState('');
  const startLoad = useLatestRequest();
  const load = useCallback(async () => {
    const isCurrent = startLoad();
    setError('');
    try {
      const query = new URLSearchParams({ branch_id: branchId, group, search });
      const res = await apiFetch<{ people: Person[]; more: boolean }>(`/floor-issues/recipients?${query}`);
      if (isCurrent()) { setPeople(res.people); setMore(res.more); }
    } catch (e: any) {
      if (isCurrent()) { setPeople(null); setError(e?.message || 'Could not load the people.'); }
    }
  }, [branchId, group, search, startLoad]);
  useEffect(() => {
    if (value) return;
    const timer = setTimeout(load, 250);
    return () => clearTimeout(timer);
  }, [load, value]);

  if (value) {
    return (
      <div className="flex items-center gap-3 p-3 rounded-xl border border-[#ded9cf] bg-[#faf8f5]">
        <Avatar name={value.name} size={36} />
        <span className="min-w-0 flex-1">
          <span className="block text-sm font-semibold text-slate-900 truncate">{value.name}</span>
          <span className="block text-xs text-slate-500 truncate">{value.detail || GROUPS[value.group]}</span>
        </span>
        <button type="button" onClick={() => onChange(null)} className="text-xs font-bold text-[#a3161b]">Change</button>
      </div>
    );
  }
  return (
    <div className="space-y-2">
      <div className="grid sm:grid-cols-2 gap-2">
        <select aria-label="Department to send to" value={group} onChange={(e) => setGroup(e.target.value)} className={field}>
          <option value="">All departments</option>
          {Object.entries(GROUPS).map(([id, label]) => <option key={id} value={id}>{label}</option>)}
        </select>
        <input aria-label="Search by name" placeholder="Search by name" value={search} onChange={(e) => setSearch(e.target.value)} className={field} />
      </div>
      <div className="max-h-56 overflow-y-auto rounded-xl border border-[#ded9cf] divide-y divide-[#f3ede6]">
        {!people ? (
          <Loading error={error} onRetry={load} />
        ) : people.length === 0 ? (
          <p className="p-4 text-sm text-slate-500">No one found.</p>
        ) : (
          people.map((p) => (
            <button type="button" key={p.id} onClick={() => onChange(p)} className="w-full flex items-center gap-3 px-3 py-2 text-left hover:bg-[#fff6f4]">
              <Avatar name={p.name} size={30} />
              <span className="min-w-0">
                <span className="block text-sm font-semibold text-slate-900 truncate">{p.name}</span>
                <span className="block text-xs text-slate-500 truncate">{p.detail || GROUPS[p.group]}</span>
              </span>
            </button>
          ))
        )}
      </div>
      {more && <p className="text-xs text-slate-500">Showing the first 50 people. Search by name to find others.</p>}
    </div>
  );
};

const BLANK = { title: '', category: 'MAINTENANCE', location: '', description: '' };

const ReportForm: React.FC<{ branchId: string; manager: boolean; onSaved: () => void }> = ({ branchId, manager, onSaved }) => {
  const [form, setForm] = useState(BLANK);
  const [photo, setPhoto] = useState('');
  const [person, setPerson] = useState<Person | null>(null);
  const [error, setError] = useState('');
  const [saving, setSaving] = useState(false);
  const set = (change: Partial<typeof BLANK>) => setForm((f) => ({ ...f, ...change }));

  const pickPhoto = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    e.target.value = '';
    if (!file) return;
    try {
      setPhoto(await compressImage(file, 1280));
      setError('');
    } catch {
      setError('That file is not a picture. Use a JPG, PNG or WEBP photo.');
    }
  };

  const save = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!form.title.trim()) return setError('Enter what the issue is.');
    if (!form.description.trim()) return setError('Describe the problem.');
    if (manager && !person) return setError('Choose who to send this issue to.');
    setError('');
    setSaving(true);
    try {
      const body = new FormData();
      Object.entries(form).forEach(([k, v]) => body.append(k, v));
      body.append('branch_id', branchId);
      if (person) body.append('assigned_to', person.id);
      if (photo) body.append('photo', await (await fetch(photo)).blob(), 'photo.jpg');
      await apiFetch('/floor-issues', { method: 'POST', body });
      showToast(person ? `Issue sent to ${person.name}.` : 'Issue sent to the college office.', 'success');
      setForm(BLANK);
      setPhoto('');
      setPerson(null);
      onSaved();
    } catch (err: any) {
      setError(err?.message || 'Could not send the issue.');
    } finally {
      setSaving(false);
    }
  };

  return (
    <Card title="Report an issue">
      <form onSubmit={save} className="space-y-4">
        <div className="grid sm:grid-cols-2 lg:grid-cols-3 gap-4">
          <Labelled label="Issue"><input value={form.title} maxLength={160} onChange={(e) => set({ title: e.target.value })} placeholder="Example: Fan not working" className={field} /></Labelled>
          <Labelled label="Type">
            <select value={form.category} onChange={(e) => set({ category: e.target.value })} className={field}>
              {Object.entries(CATEGORIES).map(([id, label]) => <option key={id} value={id}>{label}</option>)}
            </select>
          </Labelled>
          <Labelled label="Where (optional)"><input value={form.location} maxLength={160} onChange={(e) => set({ location: e.target.value })} placeholder="Example: Room 102" className={field} /></Labelled>
        </div>
        <Labelled label="Description"><textarea rows={4} value={form.description} onChange={(e) => set({ description: e.target.value })} className={field} /></Labelled>
        <div className="grid lg:grid-cols-2 gap-4">
          <div className="space-y-1.5">
            <p className="text-xs font-semibold text-slate-700">Picture (optional)</p>
            {photo ? (
              <div className="relative inline-block">
                <img src={photo} alt="The picture you chose" className="max-h-48 rounded-xl border border-[#ded9cf]" />
                <button type="button" onClick={() => setPhoto('')} aria-label="Remove picture" className="absolute top-2 right-2 p-1.5 rounded-lg bg-white shadow"><X className="w-4 h-4 text-slate-600" /></button>
              </div>
            ) : (
              <label className={`${otherButton} cursor-pointer focus-within:ring-2 focus-within:ring-[#a3161b]`}>
                <Camera className="w-4 h-4" /> Add picture
                <input type="file" accept="image/jpeg,image/png,image/webp" onChange={pickPhoto} className="sr-only" />
              </label>
            )}
          </div>
          <div className="space-y-1.5">
            <p className="text-xs font-semibold text-slate-700">Send to</p>
            {manager ? <PersonPicker branchId={branchId} value={person} onChange={setPerson} /> : <p className="text-sm text-slate-600">College office. They will forward it to the right person.</p>}
          </div>
        </div>
        {error && <p role="alert" className="text-sm font-semibold text-red-700">{error}</p>}
        <button type="submit" disabled={saving} className={mainButton}><Send className="w-3.5 h-3.5" /> {saving ? 'Sending…' : 'Send issue'}</button>
      </form>
    </Card>
  );
};

const IssueView: React.FC<{ id: string; branchId: string; onBack: () => void }> = ({ id, branchId, onBack }) => {
  const [issue, setIssue] = useState<IssueDetails | null>(null);
  const [error, setError] = useState('');
  const [forwarding, setForwarding] = useState(false);
  const [person, setPerson] = useState<Person | null>(null);
  const [note, setNote] = useState('');
  const [busy, setBusy] = useState(false);

  const startLoad = useLatestRequest();
  const load = useCallback(async () => {
    const isCurrent = startLoad();
    setError('');
    try {
      const res = await apiFetch<{ issue: IssueDetails }>(`/floor-issues/${id}`);
      if (isCurrent()) setIssue(res.issue);
    } catch (e: any) {
      if (isCurrent()) setError(e?.message || 'Could not load this issue.');
    }
  }, [id, startLoad]);
  useEffect(() => { load(); }, [load]);

  const send = async (path: string, method: string, body: object, done: string) => {
    setBusy(true);
    try {
      const res = await apiFetch<{ issue: IssueDetails }>(`/floor-issues/${id}${path}`, { method, body: JSON.stringify(body) });
      setIssue(res.issue);
      showToast(done, 'success');
      return true;
    } catch (e: any) {
      showToast(e?.message || 'Could not save the change.', 'error');
      return false;
    } finally {
      setBusy(false);
    }
  };
  const setStatus = (status: Status, done: string) => send('', 'PUT', { status }, done);
  const forward = async () => {
    if (person && (await send('/forward', 'POST', { to: person.id, note }, `Issue forwarded to ${person.name}.`))) {
      setForwarding(false);
      setPerson(null);
      setNote('');
    }
  };

  if (!issue) {
    return (
      <div className="space-y-5 max-w-7xl mx-auto">
        <PageHead title="Issue" onBack={onBack} />
        <Card><Loading error={error} onRetry={load} /></Card>
      </div>
    );
  }

  const facts: [string, string][] = [
    ['Name', issue.reporter_name],
    ['Department', [GROUPS[issue.reporter_group], issue.reporter_detail].filter(Boolean).join(' · ')],
    ['Date & time', `${dateText(issue.created_at)}, ${timeText(issue.created_at)}`],
    ['Type', categoryText(issue.category)],
    ['Where', issue.location],
    ['With', issue.assigned_to_name || 'College office'],
    ...(issue.resolved_at ? [['Solved on', `${dateText(issue.resolved_at)}, ${timeText(issue.resolved_at)}`] as [string, string]] : []),
  ];
  const solved = issue.status === 'RESOLVED';
  return (
    <div className="space-y-5 max-w-7xl mx-auto">
      <PageHead title={issue.title} sub={`Reported by ${issue.reporter_name}`} onBack={onBack}
        right={<>{issue.is_demo && <Pill tone="grey">Demo</Pill>}<StatusPill status={issue.status} /></>} />
      <div className="grid lg:grid-cols-3 gap-5 items-start">
        <div className="lg:col-span-2 space-y-5">
          <Card>
            <dl className="grid sm:grid-cols-2 gap-x-6 gap-y-4">
              {facts.map(([label, value]) => (
                <div key={label} className="min-w-0">
                  <dt className="text-xs text-slate-500">{label}</dt>
                  <dd className="text-sm font-semibold text-slate-900 break-words">{value || '-'}</dd>
                </div>
              ))}
            </dl>
          </Card>
          <Card title="Description"><p className="text-sm text-slate-800 whitespace-pre-wrap break-words">{issue.description}</p></Card>
          <Card title="Picture">
            {issue.photo_url ? (
              <a href={issue.photo_url} target="_blank" rel="noreferrer" title="Open full size"><img src={issue.photo_url} alt={`Picture of: ${issue.title}`} className="max-h-96 max-w-full rounded-xl border border-[#ece4da]" /></a>
            ) : (
              <p className="text-sm text-slate-500">No picture was uploaded.</p>
            )}
          </Card>
        </div>
        <div className="space-y-5">
          {issue.can_update && (
            <Card title="Actions">
              <div className="flex flex-wrap gap-2">
                {issue.can_forward && !solved && !forwarding && <button onClick={() => setForwarding(true)} className={mainButton}><Send className="w-3.5 h-3.5" /> Forward</button>}
                {issue.status === 'OPEN' && <button disabled={busy} onClick={() => setStatus('IN_PROGRESS', 'Marked as in progress.')} className={otherButton}>Start work</button>}
                {!solved && <button disabled={busy} onClick={() => setStatus('RESOLVED', 'Marked as solved.')} className={otherButton}><CheckCircle2 className="w-3.5 h-3.5" /> Mark as solved</button>}
                {solved && <button disabled={busy} onClick={() => setStatus('OPEN', 'Issue opened again.')} className={otherButton}>Open again</button>}
              </div>
              {forwarding && !solved && (
                <div className="mt-4 space-y-3">
                  <p className="text-xs font-semibold text-slate-700">Forward to</p>
                  <PersonPicker branchId={branchId} value={person} onChange={setPerson} />
                  <Labelled label="Note (optional)"><textarea rows={2} maxLength={1000} value={note} onChange={(e) => setNote(e.target.value)} className={field} /></Labelled>
                  <div className="flex gap-2">
                    <button disabled={busy || !person} onClick={forward} className={mainButton}>Send</button>
                    <button onClick={() => { setForwarding(false); setPerson(null); }} className={otherButton}>Cancel</button>
                  </div>
                </div>
              )}
            </Card>
          )}
          <Card title="History">
            <ol className="space-y-3">
              {issue.history.map((h) => (
                <li key={h.id} className="pl-3 border-l-2 border-[#e6c9a0]">
                  <p className="text-sm font-semibold text-slate-900">{STEPS[h.action] || h.action}{h.to_name && ` to ${h.to_name}`}</p>
                  {h.note && <p className="text-sm text-slate-700 break-words">{h.note}</p>}
                  <p className="text-xs text-slate-500">{h.actor_name} · {dateText(h.created_at)}, {timeText(h.created_at)}</p>
                </li>
              ))}
              {issue.history.length === 0 && <li className="text-sm text-slate-500">No changes yet.</li>}
            </ol>
          </Card>
        </div>
      </div>
    </div>
  );
};
