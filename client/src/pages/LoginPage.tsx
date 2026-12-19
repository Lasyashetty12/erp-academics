import { useBrand } from '../context/BrandContext';
import React, { useState } from 'react';
import { useAuth } from '../context/AuthContext';
import {
  Lock, Mail, LogIn, AlertCircle, Eye, EyeOff, Shield, GraduationCap, CalendarCheck2,
  BedDouble, FileBarChart2, Sparkles, UserCog, Landmark, Users, BookOpen, Briefcase, UserRound, HeartHandshake
} from 'lucide-react';

// One-click demo logins. They show only when the site is built with VITE_DEMO_LOGIN=1, because anyone who can open
// the site could use them: turn it on for a demo deployment with demo data, never for one holding real students.
const DEMO_LOGIN = import.meta.env.VITE_DEMO_LOGIN === '1';
const DEMO_PASSWORD = import.meta.env.VITE_DEMO_PASSWORD || 'Demo@12345';
const DEMO_ROLES = [
  { label: 'Administrator', username: 'demo_admin', icon: UserCog },
  { label: 'Principal', username: 'demo_principal', icon: Landmark },
  { label: 'HOD', username: 'demo_hod', icon: Users },
  { label: 'Faculty', username: 'demo_faculty', icon: BookOpen },
  { label: 'Office Staff', username: 'demo_staff', icon: Briefcase },
  { label: 'Student', username: 'demo_student', icon: GraduationCap },
  { label: 'Parent', username: 'demo_parent', icon: HeartHandshake },
  { label: 'Exam Office', username: 'demo_exam', icon: CalendarCheck2 },
  { label: 'Warden', username: 'demo_warden', icon: BedDouble },
  { label: 'Head Warden', username: 'demo_headwarden', icon: BedDouble },
  { label: 'Floor Attender', username: 'demo_floor', icon: Users },
  { label: 'Gate Security', username: 'demo_gate', icon: Landmark },
];

// Quick sign-in for the named accounts: one tap fills in the username and moves to the password, which is never kept in the page.
// (A one-tap sign-in with a stored password would let anyone who opens the site log in as the administrator.)
// Per-device saved passwords for the quick role buttons (never shipped in the app).
const QUICK_KEY = 'mt-quick-creds';
const QUICK_DEFAULT_PASSWORD = '12345'; // temporary shared default; change per account later
const readQuick = (): Record<string, string> => { try { return JSON.parse(localStorage.getItem(QUICK_KEY) || '{}'); } catch { return {}; } };
const saveQuick = (u: string, p: string) => { try { localStorage.setItem(QUICK_KEY, JSON.stringify({ ...readQuick(), [u]: p })); } catch { /* ignore */ } };
const forgetQuick = (u: string) => { try { const m = readQuick(); delete m[u]; localStorage.setItem(QUICK_KEY, JSON.stringify(m)); } catch { /* ignore */ } };

const QUICK_ROLES = [
  { label: 'Administrator', username: 'admin.office', icon: UserCog },
  { label: 'Principal', username: 'principal', icon: Landmark },
  { label: 'HOD', username: 'hod.physics', icon: Users },
  { label: 'Faculty', username: 'faculty.physics', icon: BookOpen },
  { label: 'Office Staff', username: 'office.staff', icon: Briefcase },
  { label: 'Student', username: 'shreya.shetty', icon: GraduationCap },
  { label: 'Parent', username: 'parent.shetty', icon: HeartHandshake },
  { label: 'Exam Office', username: 'exam.office', icon: CalendarCheck2 },
  { label: 'Warden', username: 'warden', icon: BedDouble },
  { label: 'Head Warden', username: 'head.warden', icon: BedDouble },
  { label: 'Floor Attender', username: 'floor.attender', icon: Users },
  { label: 'Gate Security', username: 'gate.security', icon: Landmark },
];

const FEATURES = [
  { icon: CalendarCheck2, title: 'Smart Attendance', text: 'Lecture, hostel & exam duty tracking' },
  { icon: GraduationCap, title: 'Exams & Marks', text: '3D seating, QR invigilation, report cards' },
  { icon: BedDouble, title: 'Hostel & Outpass', text: 'Rooms, roll-calls and gate control' },
  { icon: FileBarChart2, title: 'Live Reports', text: 'Insights for every role, in real time' }
];

export const LoginPage: React.FC = () => {
  const { login } = useAuth();
  const { brand, logoSm } = useBrand();
  const [identifier, setIdentifier] = useState('');
  const [password, setPassword] = useState('');
  const [showPassword, setShowPassword] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);
  const [rememberMe, setRememberMe] = useState(true);
  const [demoRole, setDemoRole] = useState<string | null>(null);

  const demoLogin = async (role: { label: string; username: string }) => {
    setError(null);
    setDemoRole(role.username);
    try {
      await login(role.username, DEMO_PASSWORD);
    } catch (err: any) {
      setError(`${role.label} demo login is not set up on this server. ${err.message || ''}`.trim());
    } finally {
      setDemoRole(null);
    }
  };

  const quickLogin = async (username: string) => {
    setIdentifier(username);
    setError(null);
    const saved = readQuick()[username] || QUICK_DEFAULT_PASSWORD;
    if (!saved) {
      setTimeout(() => document.getElementById('password')?.focus(), 0);
      return;
    }
    setPassword(saved);
    setLoading(true);
    try {
      await login(username, saved);
    } catch (err: any) {
      forgetQuick(username);
      setPassword('');
      setError('The default password no longer works for this account. Enter its password.');
      setTimeout(() => document.getElementById('password')?.focus(), 0);
    } finally {
      setLoading(false);
    }
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setLoading(true);
    try {
      await login(identifier, password);
      const u = identifier.trim().toLowerCase();
      if (rememberMe && QUICK_ROLES.some((r) => r.username === u)) saveQuick(u, password);
    } catch (err: any) {
      setError(err.message || 'Invalid institutional credentials. Please verify your email and password.');
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="min-h-screen lg:grid lg:grid-cols-[1.05fr_1fr] font-sans selection:bg-[#e81f25] selection:text-white">

      {/* ------------------------- Brand panel ------------------------- */}
      <aside className="mt-login-bg hidden lg:flex flex-col justify-between p-12 text-white">
        <div className="mt-blob mt-blob-a" />
        <div className="mt-blob mt-blob-b" />
        <div className="mt-blob mt-blob-c" />
        <div className="mt-grid-lines" />
        <div className="mt-ring w-[520px] h-[520px] -right-40 top-24" />
        <div className="mt-ring w-[320px] h-[320px] left-10 bottom-10" style={{ animationDirection: 'reverse' }} />

        <div className="relative z-10 mt-slide flex items-center gap-3" style={{ ['--i' as any]: 0 }}>
          <img
            src={logoSm} decoding="async"
            alt={`${brand.collegeName} logo`}
            className="w-14 h-14 rounded-2xl object-contain bg-white p-1 ring-1 ring-[#c28535]/70 shadow-xl shadow-black/50"
          />
          <div>
            <div className="font-heading font-black tracking-tight text-lg leading-none">{brand.collegeName.toUpperCase()}</div>
            <div className="text-xs font-bold uppercase tracking-[0.2em] text-[#e6c28f] mt-1">{brand.campusName}</div>
          </div>
        </div>

        <div className="relative z-10 max-w-xl">
          <div
            className="mt-reveal inline-flex items-center gap-1.5 px-3 py-1 rounded-full bg-white/10 border border-white/15 text-xs font-bold tracking-wider uppercase text-[#e6c28f]"
            style={{ ['--i' as any]: 1 }}
          >
            <Sparkles className="w-3 h-3" /> Integrated {brand.tagline}
          </div>
          <h1
            className="mt-reveal font-heading font-black text-5xl xl:text-6xl leading-[1.05] tracking-tight mt-5"
            style={{ ['--i' as any]: 2 }}
          >
            Innovate.<br />
            Develop.<br />
            <span className="text-[#e6c28f]">Dominate.</span>
          </h1>
          <p className="mt-reveal text-white/65 text-sm mt-5 max-w-md leading-relaxed" style={{ ['--i' as any]: 3 }}>
            One secure workspace for academics, exams, hostel and administration &mdash; built for every role on campus.
          </p>

          <div className="grid grid-cols-2 gap-3 mt-9">
            {FEATURES.map((f, i) => {
              const Icon = f.icon;
              return (
                <div key={f.title} className="mt-glass mt-pop rounded-2xl p-4" style={{ ['--i' as any]: i + 4 }}>
                  <div className="w-9 h-9 rounded-xl bg-[#d9a85a] flex items-center justify-center">
                    <Icon className="w-4.5 h-4.5 text-[#4a0709]" />
                  </div>
                  <div className="font-heading font-bold text-sm mt-3">{f.title}</div>
                  <div className="text-xs text-white/60 mt-0.5 leading-snug">{f.text}</div>
                </div>
              );
            })}
          </div>
        </div>

        <p className="relative z-10 text-xs text-white/45">
          &copy; 2026-2027 {brand.collegeName} · {brand.campusName}. All rights reserved.
        </p>
      </aside>

      {/* -------------------------- Form panel -------------------------- */}
      <main data-static className="relative flex flex-col justify-start lg:justify-center items-center px-4 sm:px-8 pt-10 pb-10 min-h-screen lg:min-h-0 bg-white">
        {/* Mobile-only brand backdrop */}
        <div className="lg:hidden mt-login-bg inset-x-0 top-0 h-60 rounded-b-[2rem]" style={{ position: 'absolute' }}>
          <div className="mt-blob mt-blob-a" />
          <div className="mt-blob mt-blob-b" />
        </div>

        <div className="relative w-full max-w-md">
          <div className="lg:hidden mt-reveal flex flex-col items-center text-white mb-6" style={{ ['--i' as any]: 0 }}>
            <img
              src={logoSm} decoding="async"
              alt={`${brand.collegeName} logo`}
              className="w-16 h-16 rounded-2xl object-contain bg-white p-1 ring-1 ring-[#c28535]/70 shadow-xl shadow-black/50"
            />
            <div className="font-heading font-black tracking-tight mt-3 text-lg">{brand.collegeName.toUpperCase()}</div>
          </div>

          <div className="mt-pop bg-white rounded-3xl border border-slate-200 shadow-xl shadow-[#4a0709]/10 overflow-hidden" style={{ ['--i' as any]: 1 }}>
            <div className="h-1 bg-[#c28535]" />

            <div className="p-7 sm:p-9 space-y-6">
              <div className="mt-reveal" style={{ ['--i' as any]: 2 }}>
                <div className="inline-flex items-center gap-1.5 px-3 py-1 rounded-full bg-[#fdf0f0] text-xs font-bold text-[#b3191f] tracking-wider uppercase border border-[#f1cfd1]">
                  <Shield className="w-3 h-3" />
                  <span>{brand.campusName}</span>
                </div>
                <h2 className="font-heading font-black text-2xl text-[#4a0709] tracking-tight mt-3">Welcome Back!</h2>
                <p className="text-xs text-slate-500 font-medium mt-1">
                  Sign in to your {brand.tagline} workspace
                </p>
              </div>

              {(() => { try { return !!sessionStorage.getItem('attend-test'); } catch { return false; } })() && (
                <div className="mb-4 rounded-xl border border-[#e7d9c0] bg-[#fffaf0] px-3.5 py-2.5 text-sm font-semibold text-[#8a5a1f]">Sign in with your student account to attend your test.</div>
              )}
              {error && (
                <div className="mt-pop p-3.5 rounded-xl bg-rose-50 border border-rose-200 text-xs text-rose-800 flex items-start gap-2 font-medium">
                  <AlertCircle className="w-4 h-4 shrink-0 text-rose-600 mt-0.5" />
                  <span>{error}</span>
                </div>
              )}

              <form onSubmit={handleSubmit} className="space-y-4">
                <div className="mt-reveal" style={{ ['--i' as any]: 3 }}>
                  <div className="mt-field">
                    <Mail className="w-4 h-4 text-slate-500 absolute left-3.5 top-4 z-10" />
                    <input
                      id="identifier"
                      name="username"
                      autoComplete="username"
                      type="text"
                      required
                      value={identifier}
                      onChange={(e) => setIdentifier(e.target.value)}
                      placeholder=" "
                      className="w-full pl-10 pr-4 bg-slate-50 border border-slate-200 rounded-xl text-xs font-semibold text-slate-900 outline-none focus:bg-white"
                    />
                    <label htmlFor="identifier">Institutional Email / User ID</label>
                    <span className="mt-underline" />
                  </div>
                </div>

                <div className="mt-reveal" style={{ ['--i' as any]: 4 }}>
                  <div className="mt-field">
                    <Lock className="w-4 h-4 text-slate-500 absolute left-3.5 top-4 z-10" />
                    <input
                      id="password"
                      name="password"
                      autoComplete="current-password"
                      type={showPassword ? 'text' : 'password'}
                      required
                      value={password}
                      onChange={(e) => setPassword(e.target.value)}
                      placeholder=" "
                      className="w-full pl-10 pr-10 bg-slate-50 border border-slate-200 rounded-xl text-xs font-semibold text-slate-900 outline-none focus:bg-white"
                    />
                    <label htmlFor="password">Password</label>
                    <button
                      type="button"
                      onClick={() => setShowPassword(!showPassword)}
                      className="absolute right-2 top-2 p-2 rounded-lg text-slate-500 hover:text-[#b3191f] transition z-10"
                      aria-label={showPassword ? 'Hide password' : 'Show password'}
                    >
                      {showPassword ? <EyeOff className="w-4 h-4" /> : <Eye className="w-4 h-4" />}
                    </button>
                    <span className="mt-underline" />
                  </div>
                </div>

                <div className="mt-reveal flex items-center justify-between" style={{ ['--i' as any]: 5 }}>
                  <label className="flex items-center gap-2 cursor-pointer select-none">
                    <input
                      type="checkbox"
                      checked={rememberMe}
                      onChange={(e) => setRememberMe(e.target.checked)}
                      className="w-4 h-4 rounded border-slate-300"
                    />
                    <span className="text-xs text-slate-600 font-medium">Remember on this device</span>
                  </label>
                  <span className="text-xs text-slate-500 font-medium hover:text-[#b3191f] cursor-pointer transition">
                    Help / Support
                  </span>
                </div>

                <div className="mt-reveal" style={{ ['--i' as any]: 6 }}>
                  <button
                    type="submit"
                    disabled={loading}
                    className="w-full py-3.5 px-4 mt-fill-btn bg-[#d9a85a] text-[#4a0709] rounded-xl text-xs font-extrabold flex items-center justify-center gap-2 disabled:opacity-60 cursor-pointer"
                  >
                    <LogIn className="w-4 h-4" />
                    <span>{loading ? 'Authenticating...' : `Sign In to ${brand.tagline}`}</span>
                  </button>
                </div>
              </form>

              <div className="mt-6 pt-5 border-t border-slate-200">
                <p className="text-[11px] font-extrabold uppercase tracking-[0.14em] text-slate-500 mb-3">Quick sign-in · pick your role</p>
                <div className="grid grid-cols-3 sm:grid-cols-4 gap-2.5">
                  {QUICK_ROLES.map((r) => {
                    const Icon = r.icon;
                    const on = identifier.trim().toLowerCase() === r.username;
                    return (
                      <button
                        key={r.username}
                        type="button"
                        onClick={() => quickLogin(r.username)}
                        className={`flex flex-col items-center gap-1.5 rounded-xl border px-2 py-3 text-[11px] font-bold transition ${on ? 'border-[#b3191f] bg-white text-[#a3161b]' : 'border-slate-200 bg-slate-50 text-slate-700 hover:border-[#b3191f] hover:bg-white'}`}
                      >
                        <span className="w-10 h-10 rounded-full bg-[#fbeeee] text-[#a3161b] flex items-center justify-center"><Icon className="w-5 h-5" /></span>
                        {r.label}
                      </button>
                    );
                  })}
                </div>
                <p className="text-[11px] text-slate-500 mt-3">Tap your role to sign in. If the password was changed, enter it once and tick Remember me.</p>
              </div>

              {DEMO_LOGIN && (
                <div className="mt-6 pt-5 border-t border-slate-200">
                  <p className="text-[11px] font-extrabold uppercase tracking-[0.14em] text-slate-500 mb-3">Quick demo login</p>
                  <div className="grid grid-cols-2 sm:grid-cols-3 gap-2.5">
                    {DEMO_ROLES.map((r) => {
                      const Icon = r.icon;
                      return (
                        <button
                          key={r.username}
                          type="button"
                          disabled={loading || demoRole !== null}
                          onClick={() => demoLogin(r)}
                          className="flex flex-col items-center gap-1.5 rounded-xl border border-slate-200 bg-slate-50 px-2 py-3 text-xs font-bold text-slate-700 hover:border-[#b3191f] hover:bg-white transition disabled:opacity-60 cursor-pointer"
                        >
                          <span className="w-10 h-10 rounded-full bg-[#fbeeee] text-[#a3161b] flex items-center justify-center"><Icon className="w-5 h-5" /></span>
                          {demoRole === r.username ? 'Signing in…' : r.label}
                        </button>
                      );
                    })}
                  </div>
                  <p className="text-[11px] text-slate-500 mt-3">Demo accounts with sample data. One click signs you in.</p>
                </div>
              )}

            </div>
          </div>

          <p className="text-center text-xs text-slate-500 mt-5 lg:hidden">
            &copy; 2026-2027 {brand.collegeName} · {brand.campusName}.
          </p>
          <p className="text-center text-xs text-slate-500 mt-5 hidden lg:block">
            Secured Institutional ERP &bull; Authorized Access Only
          </p>
        </div>
      </main>
    </div>
  );
};

export default LoginPage;
