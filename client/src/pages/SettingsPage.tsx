import React, { useEffect, useState } from 'react';
import { Bell, BellOff, BellRing, ImagePlus, Palette, RotateCcw, ShieldAlert, Smartphone } from 'lucide-react';
import { PageHead, TabBar } from '../academic/ui';
import { usePS } from '../academic/persist';
import { useAuth } from '../context/AuthContext';
import { useBrand } from '../context/BrandContext';
import {
  getPushStatus, enablePushNotifications, disablePushNotifications, PushStatus
} from '../utils/pushNotifications';
import { AccountSettings } from './AccountSettings';

const cardCls = 'bg-white rounded-2xl border border-slate-200 shadow-xs';


const MAX_LOGO_PX = 256;
const toLogoDataUrl = (file: File) => new Promise<string>((resolve, reject) => {
  if (!/^image\/(png|jpeg|webp)$/.test(file.type)) return reject(new Error('Upload a PNG, JPG or WebP image.'));
  const url = URL.createObjectURL(file);
  const img = new Image();
  img.onload = () => {
    const k = Math.min(1, MAX_LOGO_PX / Math.max(img.width, img.height));
    const c = document.createElement('canvas');
    c.width = Math.round(img.width * k); c.height = Math.round(img.height * k);
    c.getContext('2d')!.drawImage(img, 0, 0, c.width, c.height);
    URL.revokeObjectURL(url);
    resolve(c.toDataURL(file.type === 'image/jpeg' ? 'image/jpeg' : 'image/png', 0.9));
  };
  img.onerror = () => { URL.revokeObjectURL(url); reject(new Error('That image could not be read.')); };
  img.src = url;
});

const inputCls = 'w-full px-3 py-2 rounded-xl border border-slate-200 text-sm text-slate-800 focus:outline-none focus:ring-2 focus:ring-indigo-200 focus:border-indigo-400';

const BrandingCard: React.FC = () => {
  const { brand, logoSm, save, reset } = useBrand();
  const [form, setForm] = useState({ collegeName: brand.collegeName, tagline: brand.tagline, campusName: brand.campusName });
  const [logo, setLogo] = useState<string | null>(null); // null = unchanged, '' = remove
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState<{ ok: boolean; text: string } | null>(null);
  const preview = logo === null ? logoSm : logo || '/logo-sm.png';

  const pick = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const f = e.target.files?.[0]; e.target.value = '';
    if (!f) return;
    try { setLogo(await toLogoDataUrl(f)); setMsg(null); } catch (err: any) { setMsg({ ok: false, text: err.message }); }
  };
  const run = async (fn: () => Promise<void>, done: string) => {
    setBusy(true); setMsg(null);
    try { await fn(); setMsg({ ok: true, text: done }); } catch (err: any) { setMsg({ ok: false, text: err.message || 'Could not save.' }); }
    setBusy(false);
  };
  const onSave = () => run(async () => { await save({ ...form, ...(logo !== null ? { logo } : {}) }); setLogo(null); }, 'Saved. The new name and logo now show everywhere.');
  const onReset = () => run(async () => { await reset(); setForm({ collegeName: 'Demo College', tagline: 'Campus ERP', campusName: 'Demo Campus' }); setLogo(null); }, 'Back to the original name and logo.');

  return (
    <div className={`${cardCls} p-6 space-y-4`}>
      <div className="flex items-center gap-3">
        <div className="w-10 h-10 rounded-xl bg-indigo-50 border border-indigo-100 flex items-center justify-center"><Palette className="w-5 h-5 text-indigo-600" /></div>
        <div>
          <div className="text-sm font-bold text-slate-800">Name and logo</div>
          <div className="text-xs text-slate-500">Shown on the login page, top bar, sidebar, page headings and printed PDFs.</div>
        </div>
      </div>
      <div className="flex items-center gap-4">
        <img src={preview} alt="Current logo" className="w-16 h-16 rounded-2xl object-contain bg-white border border-slate-200 p-1" />
        <div className="flex flex-wrap gap-2">
          <label className="inline-flex items-center gap-1.5 px-3 py-2 bg-slate-900 hover:bg-slate-800 text-white text-xs font-semibold rounded-xl cursor-pointer transition">
            <ImagePlus className="w-3.5 h-3.5" /> Choose logo
            <input type="file" accept="image/png,image/jpeg,image/webp" className="sr-only" onChange={pick} />
          </label>
          {(logo || (logo === null && brand.logo)) && (
            <button type="button" onClick={() => setLogo('')} className="px-3 py-2 text-xs font-semibold rounded-xl border border-slate-200 text-slate-700 hover:bg-slate-50">Remove logo</button>
          )}
        </div>
      </div>
      <div className="grid sm:grid-cols-2 gap-3">
        <label className="sm:col-span-2 text-xs font-semibold text-slate-700">College name
          <input className={`${inputCls} mt-1`} maxLength={80} value={form.collegeName} onChange={(e) => setForm({ ...form, collegeName: e.target.value })} />
        </label>
        <label className="text-xs font-semibold text-slate-700">Campus name
          <input className={`${inputCls} mt-1`} maxLength={60} value={form.campusName} onChange={(e) => setForm({ ...form, campusName: e.target.value })} />
        </label>
        <label className="text-xs font-semibold text-slate-700">Tagline
          <input className={`${inputCls} mt-1`} maxLength={40} value={form.tagline} onChange={(e) => setForm({ ...form, tagline: e.target.value })} />
        </label>
      </div>
      {msg && <div role="status" className={`text-xs font-medium ${msg.ok ? 'text-emerald-700' : 'text-red-600'}`}>{msg.text}</div>}
      <div className="flex gap-2">
        <button onClick={onSave} disabled={busy || !form.collegeName.trim() || !form.campusName.trim() || !form.tagline.trim()} className="px-4 py-2 bg-indigo-600 hover:bg-indigo-700 disabled:opacity-50 text-white text-xs font-semibold rounded-xl transition">{busy ? 'Saving…' : 'Save changes'}</button>
        <button onClick={onReset} disabled={busy} className="inline-flex items-center gap-1.5 px-4 py-2 text-xs font-semibold rounded-xl border border-slate-200 text-slate-700 hover:bg-slate-50 disabled:opacity-50"><RotateCcw className="w-3.5 h-3.5" /> Reset to original</button>
      </div>
    </div>
  );
};

const COLLEGE = 'College settings';
const NOTIFICATIONS = 'Notifications';

export const SettingsPage: React.FC<{ onBack: () => void }> = ({ onBack }) => {
  const { user } = useAuth();
  const [tab, setTab] = usePS('settings', 'tab', COLLEGE);
  if (user?.role !== 'ADMIN' && user?.role !== 'PRINCIPAL') return <div className="max-w-2xl mx-auto"><NotificationSettings /></div>;
  const account = user.role === 'ADMIN' ? 'Admin settings' : 'My account';
  return (
    <div className="space-y-5 max-w-4xl mx-auto">
      <PageHead title="Settings" sub="College details, your account and notifications" onBack={onBack} />
      <TabBar items={[COLLEGE, account, NOTIFICATIONS]} value={tab} onChange={setTab} />
      {tab === COLLEGE ? <BrandingCard /> : tab === account ? <AccountSettings /> : <NotificationSettings />}
    </div>
  );
};

const NotificationSettings: React.FC = () => {
  const [status, setStatus] = useState<PushStatus | null>(null);
  const [isBusy, setIsBusy] = useState(false);
  const [feedback, setFeedback] = useState<string | null>(null);

  const refresh = async () => setStatus(await getPushStatus());

  useEffect(() => {
    refresh();
  }, []);

  const handleEnable = async () => {
    setIsBusy(true);
    setFeedback(null);
    const res = await enablePushNotifications();
    setFeedback(res.message);
    await refresh();
    setIsBusy(false);
  };

  const handleDisable = async () => {
    setIsBusy(true);
    setFeedback(null);
    const res = await disablePushNotifications();
    setFeedback(res.message);
    await refresh();
    setIsBusy(false);
  };

  const renderStatusBadge = () => {
    if (!status) return null;
    if (status.supportState === 'unsupported') {
      return <span className="px-2.5 py-1 rounded-full text-[11px] font-bold bg-slate-100 text-slate-500">Unsupported on this device</span>;
    }
    if (status.supportState === 'denied') {
      return <span className="px-2.5 py-1 rounded-full text-[11px] font-bold bg-rose-100 text-rose-700">Permission Denied</span>;
    }
    if (status.subscribedOnThisDevice) {
      return <span className="px-2.5 py-1 rounded-full text-[11px] font-bold bg-emerald-100 text-emerald-700">Enabled on this device</span>;
    }
    return <span className="px-2.5 py-1 rounded-full text-[11px] font-bold bg-amber-100 text-amber-700">Disabled</span>;
  };

  return (
    <div className="space-y-6">
      <div className={`${cardCls} p-6`}>
        <div className="flex items-center gap-2 mb-1">
          <Bell className="w-5 h-5 text-indigo-600" />
          <h1 className="text-lg font-bold text-slate-900">Notification Settings</h1>
        </div>
        <p className="text-xs text-slate-500">Manage real device/browser notifications for this account.</p>
      </div>

      <div className={`${cardCls} p-6 space-y-4`}>
        <div className="flex items-center justify-between">
          <div className="flex items-center gap-3">
            <div className="w-10 h-10 rounded-xl bg-indigo-50 border border-indigo-100 flex items-center justify-center">
              <BellRing className="w-5 h-5 text-indigo-600" />
            </div>
            <div>
              <div className="text-sm font-bold text-slate-800">Push Notifications</div>
              <div className="text-xs text-slate-500">Get notified even when this site isn't open.</div>
            </div>
          </div>
          {renderStatusBadge()}
        </div>

        {status?.deviceCountForUser ? (
          <div className="flex items-center gap-1.5 text-xs text-slate-500">
            <Smartphone className="w-3.5 h-3.5" />
            Enabled on {status.deviceCountForUser} device{status.deviceCountForUser > 1 ? 's' : ''} for your account.
          </div>
        ) : null}

        {status?.supportState === 'unsupported' && (
          <div className="flex items-start gap-2 bg-slate-50 border border-slate-200 rounded-xl p-3 text-xs text-slate-600">
            <ShieldAlert className="w-4 h-4 shrink-0 mt-0.5 text-slate-500" />
            <span>
              Your browser doesn't support push notifications. On iPhone/iPad: open this site in Safari, tap Share, then
              "Add to Home Screen" — after that, open it from the Home Screen icon and try again here.
            </span>
          </div>
        )}

        {status?.supportState === 'denied' && (
          <div className="flex items-start gap-2 bg-rose-50 border border-rose-200 rounded-xl p-3 text-xs text-rose-700">
            <ShieldAlert className="w-4 h-4 shrink-0 mt-0.5" />
            <span>Notifications are blocked at the browser/device level. Open your browser's site settings for this page and allow notifications, then come back here.</span>
          </div>
        )}

        {feedback && (
          <div className="text-xs text-slate-600 bg-slate-50 border border-slate-200 rounded-xl p-3">{feedback}</div>
        )}

        <div className="flex gap-2">
          {status?.subscribedOnThisDevice ? (
            <button
              onClick={handleDisable}
              disabled={isBusy}
              className="inline-flex items-center gap-1.5 px-4 py-2 bg-white hover:bg-slate-50 border border-slate-200 text-slate-700 text-xs font-semibold rounded-xl transition"
            >
              <BellOff className="w-3.5 h-3.5" /> {isBusy ? 'Working…' : 'Disable Notifications'}
            </button>
          ) : (
            <button
              onClick={handleEnable}
              disabled={isBusy || status?.supportState === 'unsupported'}
              className="inline-flex items-center gap-1.5 px-4 py-2 bg-indigo-600 hover:bg-indigo-700 disabled:opacity-50 text-white text-xs font-semibold rounded-xl transition"
            >
              <Bell className="w-3.5 h-3.5" /> {isBusy ? 'Working…' : 'Enable Notifications'}
            </button>
          )}
        </div>
      </div>
    </div>
  );
};
