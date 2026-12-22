import React, { useCallback, useEffect, useState } from 'react';
import { ChevronDown, RefreshCw } from 'lucide-react';
import { useAuth } from '../context/AuthContext';
import { apiFetch } from '../services/api';
import { useLatestRequest } from './latest';
import { showToast } from '../utils/toast';
import { Avatar, Card, Empty, Pill } from './uiPeople';

interface HostelRequest {
  id: string;
  name: string;
  register_number: string;
  photo_url: string | null;
  is_active: number;
  class_name: string;
  section_name: string;
  batch_name: string;
  hostel_bed_number: string | null;
}

interface StudentDetails {
  gender: string | null;
  date_of_birth: string | null;
  phone: string | null;
  email: string | null;
  address: string | null;
  parent_name: string;
  parent_phone: string;
  sslc_result: string | null;
  created_at: string;
}

const titleCase = (v: string | null) => (v ? v.charAt(0).toUpperCase() + v.slice(1).toLowerCase() : '');
const dateText = (v: string | null) => {
  const d = v ? new Date(v) : null;
  return d && !Number.isNaN(d.getTime()) ? d.toLocaleDateString('en-IN', { day: 'numeric', month: 'short', year: 'numeric' }) : v || '';
};

const ErrorRetry: React.FC<{ text: string; onRetry: () => void }> = ({ text, onRetry }) => (
  <div className="py-6 text-center space-y-3">
    <p className="text-sm text-red-700 font-semibold">{text}</p>
    <button onClick={onRetry} className="inline-flex items-center gap-2 px-4 py-2 rounded-xl bg-[#a3161b] text-white text-xs font-bold">
      <RefreshCw className="w-3.5 h-3.5" /> Try again
    </button>
  </div>
);

/** Students saved with "Stays in the hostel" ticked who do not have a bed yet. Only a warden approves one and gives the room. */
export const HostelRequests: React.FC = () => {
  const { currentBranch, user } = useAuth();
  const isWarden = user?.role === 'WARDEN' || user?.role === 'HEAD_WARDEN';
  const branchId = currentBranch?.id || '';
  const [requests, setRequests] = useState<HostelRequest[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [openId, setOpenId] = useState('');

  const startLoad = useLatestRequest();
  const load = useCallback(async () => {
    const isCurrent = startLoad();
    setLoading(true);
    setError('');
    try {
      const res = await apiFetch<{ students: HostelRequest[] }>(`/students?branch_id=${branchId}&residence_status=RESIDENT`);
      if (isCurrent()) setRequests((res.students || []).filter((s) => s.is_active && !s.hostel_bed_number));
    } catch (e: any) {
      if (isCurrent()) setError(e?.message || 'Could not load hostel requests.');
    } finally {
      if (isCurrent()) setLoading(false);
    }
  }, [branchId, startLoad]);

  useEffect(() => {
    load();
  }, [load]);

  return (
    <Card title="Hostel requests" right={!loading && !error ? <Pill tone="gold">{requests.length} waiting</Pill> : undefined}>
      {loading ? (
        <p className="py-10 text-center text-sm text-slate-500">Loading…</p>
      ) : error ? (
        <ErrorRetry text={error} onRetry={load} />
      ) : requests.length === 0 ? (
        <Empty text="No hostel requests waiting. Students added with “Stays in the hostel” ticked wait here until a warden approves and allots a room." />
      ) : (
        <ul className="divide-y divide-[#f3ede6]">
          {requests.map((r) => {
            const open = r.id === openId;
            return (
              <li key={r.id}>
                <button onClick={() => setOpenId(open ? '' : r.id)} aria-expanded={open} className="w-full flex flex-wrap items-center gap-3 py-3 text-left">
                  <Avatar name={r.name} src={r.photo_url} size={44} square />
                  <span className="min-w-0 flex-1">
                    <span className="block text-sm font-semibold text-slate-900 truncate">{r.name}</span>
                    <span className="block text-xs text-slate-500">
                      {r.class_name} - {r.section_name} · Roll {r.register_number}
                    </span>
                  </span>
                  <Pill tone="amber">Waiting for warden approval</Pill>
                  <ChevronDown className={`w-4 h-4 text-slate-500 transition-transform ${open ? 'rotate-180' : ''}`} />
                </button>
                {open && <RequestDetails request={r} canDecide={isWarden} onDecided={() => { setOpenId(''); load(); }} />}
              </li>
            );
          })}
        </ul>
      )}
    </Card>
  );
};

interface FreeBed { id: string; label: string }

/** The warden's buttons: approve (the first free bed, or a room picked here) or reject. */
const Decision: React.FC<{ request: HostelRequest; onDecided: () => void }> = ({ request, onDecided }) => {
  const { currentBranch } = useAuth();
  const [beds, setBeds] = useState<FreeBed[]>([]);
  const [bedId, setBedId] = useState('');
  const [busy, setBusy] = useState(false);
  useEffect(() => {
    apiFetch<{ beds: { id: string; student_id: string | null; room_number: string; bed_number: string; block_id: string }[]; blocks: { id: string; name: string }[] }>(`/hostel/hierarchy?branch_id=${encodeURIComponent(currentBranch?.id || '')}`)
      .then((h) => {
        const block = new Map(h.blocks.map((b) => [b.id, b.name]));
        setBeds(h.beds.filter((b) => !b.student_id).map((b) => ({ id: b.id, label: `${block.get(b.block_id) || ''} · Room ${b.room_number} · ${b.bed_number}` })));
      })
      .catch(() => setBeds([]));
  }, [currentBranch?.id]);
  const decide = async (what: 'approve' | 'reject') => {
    if (what === 'reject' && !window.confirm(`Reject the hostel request of ${request.name}?`)) return;
    setBusy(true);
    try {
      const r = await apiFetch<{ message: string }>(`/hostel/requests/${request.id}/${what}`, { method: 'POST', body: JSON.stringify(what === 'approve' && bedId ? { bed_id: bedId } : {}) });
      showToast(r.message, 'success');
      onDecided();
    } catch (e: any) {
      showToast(e?.message || 'Could not save the decision.', 'error');
      setBusy(false);
    }
  };
  return (
    <div className="mb-4 flex flex-wrap items-center gap-3">
      <select aria-label="Room and bed" value={bedId} onChange={(e) => setBedId(e.target.value)} className="rounded-xl border border-[#ded9cf] bg-white px-3 py-2 text-sm">
        <option value="">First free bed in the matching hostel</option>
        {beds.map((b) => <option key={b.id} value={b.id}>{b.label}</option>)}
      </select>
      <button type="button" disabled={busy} onClick={() => decide('approve')} className="px-4 py-2 rounded-xl bg-[#a3161b] text-white text-xs font-semibold disabled:opacity-50">Approve and allot room</button>
      <button type="button" disabled={busy} onClick={() => decide('reject')} className="px-4 py-2 rounded-xl border border-[#ded9cf] bg-white text-xs font-semibold text-slate-700 hover:text-red-600 disabled:opacity-50">Reject</button>
    </div>
  );
};

const RequestDetails: React.FC<{ request: HostelRequest; canDecide: boolean; onDecided: () => void }> = ({ request, canDecide, onDecided }) => {
  const [details, setDetails] = useState<StudentDetails | null>(null);
  const [error, setError] = useState('');

  const startLoad = useLatestRequest();
  const load = useCallback(async () => {
    const isCurrent = startLoad();
    setError('');
    try {
      const res = await apiFetch<{ profile: StudentDetails }>(`/students/${request.id}`);
      if (isCurrent()) setDetails(res.profile);
    } catch (e: any) {
      if (isCurrent()) setError(e?.message || 'Could not load student details.');
    }
  }, [request.id, startLoad]);

  useEffect(() => {
    load();
  }, [load]);

  if (error) return <ErrorRetry text={error} onRetry={load} />;
  if (!details) return <p className="pb-4 text-sm text-slate-500">Loading details…</p>;

  const rows: [string, string | null][] = [
    ['Student name', request.name],
    ['Register / Roll number', request.register_number],
    ['Class & Section', `${request.class_name} - ${request.section_name}`],
    ['Batch', request.batch_name],
    ['Gender', titleCase(details.gender)],
    ['Date of birth', dateText(details.date_of_birth)],
    ['SSLC result', details.sslc_result],
    ['Parent name', details.parent_name],
    ['Parent mobile', details.parent_phone],
    ['Student mobile', details.phone],
    ['Email', details.email],
    ['Address', details.address],
    ['Stays in the hostel', 'Yes'],
    ['Requested on', dateText(details.created_at)],
  ];
  return (
    <>
    <dl className="mb-4 p-4 rounded-2xl bg-[#faf8f5] grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-x-6 gap-y-3">
      {rows.map(([label, value]) => (
        <div key={label} className="min-w-0">
          <dt className="text-xs text-slate-500">{label}</dt>
          <dd className="text-sm font-semibold text-slate-900 break-words">{value || '-'}</dd>
        </div>
      ))}
    </dl>
    {canDecide ? <Decision request={request} onDecided={onDecided} /> : <p className="mb-4 text-xs text-slate-500">Only a warden can approve this request and give the room.</p>}
    </>
  );
};
