import React, { useCallback, useEffect, useState } from 'react';
import { ChevronDown, RefreshCw } from 'lucide-react';
import { useAuth } from '../context/AuthContext';
import { apiFetch } from '../services/api';
import { useLatestRequest } from './latest';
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

/** Students saved with "Stays in the hostel" ticked who do not have a bed yet. */
export const HostelRequests: React.FC = () => {
  const { currentBranch } = useAuth();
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
        <Empty text="No hostel requests yet. Students added with “Stays in the hostel” ticked will show here." />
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
                  <Pill tone="amber">Waiting for review</Pill>
                  <ChevronDown className={`w-4 h-4 text-slate-500 transition-transform ${open ? 'rotate-180' : ''}`} />
                </button>
                {open && <RequestDetails request={r} />}
              </li>
            );
          })}
        </ul>
      )}
    </Card>
  );
};

const RequestDetails: React.FC<{ request: HostelRequest }> = ({ request }) => {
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
    <dl className="mb-4 p-4 rounded-2xl bg-[#faf8f5] grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-x-6 gap-y-3">
      {rows.map(([label, value]) => (
        <div key={label} className="min-w-0">
          <dt className="text-xs text-slate-500">{label}</dt>
          <dd className="text-sm font-semibold text-slate-900 break-words">{value || '-'}</dd>
        </div>
      ))}
    </dl>
  );
};
