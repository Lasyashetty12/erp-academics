import React, { useEffect, useState } from 'react';
import { PhotoBox } from '../academic/uiPeople';
import { useAuth } from '../context/AuthContext';
import { apiFetch } from '../services/api';
import { Mail, Phone, Briefcase, KeyRound, Users } from 'lucide-react';

const ROLE_LABELS: Record<string, string> = {
  ADMIN: 'Administrator',
  PRINCIPAL: 'Principal',
  HOD: 'Head of Department',
  TEACHER: 'Faculty',
  STUDENT: 'Student',
  PARENT: 'Parent',
  STAFF: 'Office Staff',
  NON_TEACHING_STAFF: 'Non-Teaching Staff',
  EXAM_DEPARTMENT: 'Exam Office',
  FLOOR_ATTENDER: 'Floor In-Charge',
  GATE_STAFF: 'Gate Security',
  WARDEN: 'Hostel Warden',
  HEAD_WARDEN: 'Head Warden',
};

interface MyProfile {
  name: string;
  role: string;
  username: string;
  login_id: string;
  email: string | null;
  phone: string | null;
  details: { label: string; value: string }[];
  children: { name: string; register_number: string | null; class_name: string }[];
}

const Tile: React.FC<{ icon?: React.ReactNode; label: string; value: string }> = ({ icon, label, value }) => (
  <div className="flex items-center gap-2.5 p-3 bg-slate-50 rounded-xl border border-slate-100 min-w-0">
    {icon}
    <div className="min-w-0">
      <span className="text-slate-500 block">{label}</span>
      <span className="font-semibold text-slate-800 break-words">{value}</span>
    </div>
  </div>
);

// "My Profile" for every role: what they sign in with, contact details and the facts of their role
// (class and parent for a student, department for faculty, children for a parent), from /api/people/me.
export const MyProfilePage: React.FC = () => {
  const { user, setMyPhoto } = useAuth();
  const [me, setMe] = useState<MyProfile | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    apiFetch<MyProfile>('/people/me')
      .then(setMe)
      .catch((e: any) => setError(e?.message || 'Could not load your profile.'));
  }, []);

  if (!user) return null;
  const role = me?.role || user.role;
  const roleLabel = ROLE_LABELS[role] || role;

  return (
    <div className="max-w-3xl mx-auto space-y-5">
      <div className="bg-white rounded-3xl p-6 border border-slate-200 shadow-xs space-y-5">
        <div className="flex items-center gap-4 border-b border-slate-100 pb-4">
          <div className="rounded-2xl bg-[#8f1218]">
            <PhotoBox name={user.name} src={user.avatar_url} uploadTo={role === 'STUDENT' ? undefined : '/people/me/photo'} onUploaded={setMyPhoto} size={84} />
          </div>
          <div className="min-w-0">
            <h2 className="text-lg font-bold text-slate-900">{me?.name || user.name}</h2>
            <p className="text-xs text-slate-500 font-semibold">{roleLabel}</p>
          </div>
        </div>

        {error && <p className="text-xs font-semibold text-red-700">{error}</p>}
        {!me && !error && <p className="text-xs text-slate-500">Loading your profile…</p>}

        {me && (
          <>
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-4 text-xs">
              <Tile icon={<KeyRound className="w-4 h-4 text-slate-500 shrink-0" />} label="Sign-in ID" value={me.login_id} />
              <Tile icon={<Briefcase className="w-4 h-4 text-slate-500 shrink-0" />} label="Role" value={roleLabel} />
              <Tile icon={<Mail className="w-4 h-4 text-slate-500 shrink-0" />} label="Email" value={me.email || 'N/A'} />
              <Tile icon={<Phone className="w-4 h-4 text-slate-500 shrink-0" />} label="Phone" value={me.phone || 'N/A'} />
            </div>

            {me.details.length > 0 && (
              <div className="space-y-3">
                <h3 className="text-sm font-bold text-slate-900">{role === 'STUDENT' ? 'Academic details' : 'Work details'}</h3>
                <div className="grid grid-cols-1 sm:grid-cols-2 gap-4 text-xs">
                  {me.details.map((d) => (
                    <Tile key={d.label} label={d.label} value={d.value} />
                  ))}
                </div>
              </div>
            )}

            {role === 'PARENT' && (
              <div className="space-y-3">
                <h3 className="text-sm font-bold text-slate-900 flex items-center gap-2"><Users className="w-4 h-4" /> My children</h3>
                {me.children.length === 0 ? (
                  <p className="text-xs text-slate-500">No children are linked to this login yet.</p>
                ) : (
                  <div className="grid grid-cols-1 sm:grid-cols-2 gap-4 text-xs">
                    {me.children.map((c) => (
                      <Tile key={`${c.name}-${c.register_number}`} label={c.class_name} value={`${c.name}${c.register_number ? ` · ${c.register_number}` : ''}`} />
                    ))}
                  </div>
                )}
              </div>
            )}
          </>
        )}

        <p className="text-[11px] text-slate-500">To change these details, contact your administrator.</p>
      </div>
    </div>
  );
};
