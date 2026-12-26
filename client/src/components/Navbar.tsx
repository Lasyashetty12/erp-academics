import React, { useState, useEffect, useRef } from 'react';
import { useAuth } from '../context/AuthContext';
import { useBrand } from '../context/BrandContext';
import { apiFetch } from '../services/api';
import { showToast } from '../utils/toast';
import { Avatar } from '../academic/uiPeople';
import {
  Building2,
  ChevronDown,
  LogOut,
  Sparkles,
  Check,
  UserCheck,
  GraduationCap,
  Menu,
  Bell,
  Search
} from 'lucide-react';

interface Notification {
  id: string;
  title: string;
  message: string | null;
  link_tab: string | null;
  is_read: number;
  created_at: string;
}

interface NavbarProps {
  onMenuClick?: () => void;
  onNavigate?: (tab: string) => void;
}

export const Navbar: React.FC<NavbarProps> = ({ onMenuClick, onNavigate }) => {
  const { user, currentBranch, logout } = useAuth();
  const { brand, logoSm } = useBrand();
  const [showNotifications, setShowNotifications] = useState(false);
  const [notifications, setNotifications] = useState<Notification[]>([]);
  const [unreadCount, setUnreadCount] = useState(0);
  const notificationsRef = useRef<HTMLDivElement>(null);

  // Close either dropdown the moment the person clicks/taps anywhere else
  // on the page (or presses Escape), same as any standard menu.
  useEffect(() => {
    if (!showNotifications) return;
    const handlePointerDown = (e: MouseEvent | TouchEvent) => {
      const target = e.target as Node;
      if (showNotifications && notificationsRef.current && !notificationsRef.current.contains(target)) {
        setShowNotifications(false);
      }
    };
    const handleKeyDown = (e: KeyboardEvent) => {
      if (e.key === 'Escape') {
        setShowNotifications(false);
      }
    };
    document.addEventListener('mousedown', handlePointerDown);
    document.addEventListener('touchstart', handlePointerDown);
    document.addEventListener('keydown', handleKeyDown);
    return () => {
      document.removeEventListener('mousedown', handlePointerDown);
      document.removeEventListener('touchstart', handlePointerDown);
      document.removeEventListener('keydown', handleKeyDown);
    };
  }, [showNotifications]);

  const notificationsOff = useRef(false);
  // Ids already on screen. After the first load, any new unread one pops up as a message.
  const seenIds = useRef<Set<string> | null>(null);
  const loadNotifications = async () => {
    try {
      const res = await apiFetch<{ notifications: Notification[]; unreadCount: number }>('/notifications/me');
      if (seenIds.current === null) {
        seenIds.current = new Set(res.notifications.map((n) => n.id));
      } else {
        const fresh = res.notifications.filter((n) => !n.is_read && !seenIds.current!.has(n.id)).reverse();
        fresh.slice(-3).forEach((n) => showToast(n.message ? `${n.title} — ${n.message}` : n.title, 'info', 9000));
        if (fresh.length > 3) showToast(`${fresh.length - 3} more new notifications`, 'info', 9000);
        res.notifications.forEach((n) => seenIds.current!.add(n.id));
      }
      setNotifications(res.notifications);
      setUnreadCount(res.unreadCount);
    } catch (err) {
      // A 404 means the notifications endpoint is not deployed: stop asking instead of retrying every minute.
      if ((err as { status?: number }).status === 404) notificationsOff.current = true;
      console.error('Failed to load notifications', err);
    }
  };

  useEffect(() => {
    if (!user) return;
    seenIds.current = null;
    if (!notificationsOff.current) loadNotifications();
    // Light polling so the badge updates without a full page refresh. Every 45 s, paused while the tab is hidden,
    // and refreshed at once when the person comes back to the tab.
    const interval = setInterval(() => {
      if (!document.hidden && !notificationsOff.current) loadNotifications();
    }, 45000);
    const onShow = () => { if (!document.hidden && !notificationsOff.current) loadNotifications(); };
    document.addEventListener('visibilitychange', onShow);
    return () => { clearInterval(interval); document.removeEventListener('visibilitychange', onShow); };
  }, [user?.id]);

  const handleNotificationClick = async (n: Notification) => {
    if (!n.is_read) {
      try {
        await apiFetch(`/notifications/${n.id}/read`, { method: 'POST' });
        setNotifications((prev) => prev.map((x) => (x.id === n.id ? { ...x, is_read: 1 } : x)));
        setUnreadCount((c) => Math.max(0, c - 1));
      } catch (err) {
        console.error(err);
      }
    }
    if (n.link_tab && onNavigate) {
      onNavigate(n.link_tab);
      setShowNotifications(false);
    }
  };

  const markAllRead = async () => {
    try {
      await apiFetch('/notifications/read-all', { method: 'POST' });
      setNotifications((prev) => prev.map((n) => ({ ...n, is_read: 1 })));
      setUnreadCount(0);
    } catch (err) {
      console.error(err);
    }
  };

  const timeAgo = (iso: string) => {
    const diffMs = Date.now() - new Date(iso).getTime();
    const mins = Math.floor(diffMs / 60000);
    if (mins < 1) return 'Just now';
    if (mins < 60) return `${mins}m ago`;
    const hrs = Math.floor(mins / 60);
    if (hrs < 24) return `${hrs}h ago`;
    return `${Math.floor(hrs / 24)}d ago`;
  };


  return (
    <header className="mt-navbar sticky top-0 z-40 shadow-md shadow-[#4a0709]/20">
      <div className="px-3 sm:px-4 md:px-6 flex items-center justify-between h-16 gap-2">
        
        {/* Left: Hamburger (mobile) + Brand & Campus Identification */}
        <div className="flex items-center gap-2 sm:gap-3 min-w-0">
          {/* Mobile menu toggle — opens the Sidebar drawer */}
          <button
            onClick={onMenuClick}
            className="md:hidden p-2 -ml-1 rounded-xl text-white/80 hover:bg-white/10 hover:text-white transition shrink-0"
            aria-label="Open menu"
          >
            <Menu className="w-5 h-5" />
          </button>

          {/* Official Institution Logo */}
          {/* the sidebar already carries the logo on desktop; show it here only on mobile */}
          <div className="md:hidden w-9 h-9 sm:w-10 sm:h-10 rounded-xl bg-white flex items-center justify-center p-0.5 shrink-0 ring-1 ring-[#c28535]/60">
            <img
              src={logoSm} decoding="async"
              alt={`${brand.collegeName} logo`}
              className="w-full h-full object-contain rounded-lg"
            />
          </div>

          <div className="min-w-0">
            <div className="flex items-center gap-2 min-w-0">
              <span className="font-extrabold text-white text-sm sm:text-base tracking-tight font-heading truncate">
                {brand.collegeName}
              </span>
              <span className="hidden sm:inline-block text-[10px] font-bold px-2 py-0.2 rounded-full bg-white/10 text-[#e6c28f] border border-white/20 shrink-0">
                {brand.tagline}
              </span>
            </div>
            <div className="hidden sm:flex text-[11px] text-[#e6c28f] font-bold items-center gap-1">
              <Building2 className="w-3 h-3 text-white/60" />
              <span>{brand.campusName}</span>
            </div>
          </div>
        </div>

        {/* Right: Active Role Badge + 1-Click Role Switcher + Logout */}
        <div className="flex items-center gap-1.5 sm:gap-3 shrink-0">

          {/* Quick search (Ctrl K) */}
          <button
            onClick={() => window.dispatchEvent(new Event('mt:open-palette'))}
            className="mt-expand hidden md:flex items-center rounded-xl border border-white/15 bg-white/10 hover:bg-white/20 text-white/85 hover:text-white text-xs font-medium"
            aria-label="Quick search"
          >
            <Search className="w-4 h-4 shrink-0 mx-2.5 my-2" />
            <span className="mt-expand-label flex items-center gap-2 whitespace-nowrap">
              Search pages
              <kbd className="text-[10px] font-semibold border border-white/25 rounded px-1.5 py-0.5 text-white/70">Ctrl K</kbd>
            </span>
          </button>

          {/* Notification Bell */}
          <div className="relative" ref={notificationsRef}>
            <button
              onClick={() => setShowNotifications(!showNotifications)}
              className="relative p-2 rounded-xl border border-white/15 bg-white/10 hover:bg-white/20 transition"
              aria-label="Notifications"
            >
              <Bell className="w-4 h-4 text-white" />
              {unreadCount > 0 && (
                <span className="absolute -top-1 -right-1 min-w-[16px] h-4 px-1 rounded-full bg-rose-500 text-white text-[9px] font-bold flex items-center justify-center">
                  {unreadCount > 9 ? '9+' : unreadCount}
                </span>
              )}
            </button>

            {showNotifications && (
              <div className="fixed left-3 right-3 top-16 sm:absolute sm:left-auto sm:right-0 sm:top-auto sm:mt-2 sm:w-80 max-w-full sm:max-w-80 bg-white rounded-2xl shadow-2xl border border-[#ecdcc6] py-2 z-50 overflow-hidden">
                <div className="px-3.5 py-2 border-b border-slate-100 flex items-center justify-between">
                  <span className="text-[11px] font-bold text-slate-500 uppercase tracking-wider">Notifications</span>
                  {unreadCount > 0 && (
                    <button onClick={markAllRead} className="text-[10px] font-bold text-blue-600 hover:underline">
                      Mark all read
                    </button>
                  )}
                </div>
                <div className="max-h-[60vh] sm:max-h-96 overflow-y-auto py-1">
                  {notifications.length === 0 ? (
                    <p className="px-3.5 py-6 text-xs text-slate-500 text-center">No notifications yet.</p>
                  ) : (
                    notifications.map((n) => (
                      <button
                        key={n.id}
                        onClick={() => handleNotificationClick(n)}
                        className={`w-full text-left px-3.5 py-2.5 hover:bg-slate-50 transition flex items-start gap-2 ${
                          !n.is_read ? 'bg-blue-50/50' : ''
                        }`}
                      >
                        {!n.is_read && <span className="w-1.5 h-1.5 rounded-full bg-blue-600 mt-1.5 shrink-0" />}
                        <div className={`min-w-0 ${n.is_read ? 'pl-3.5' : ''}`}>
                          <p className="text-xs font-bold text-slate-800 truncate">{n.title}</p>
                          {n.message && <p className="text-[11px] text-slate-500 line-clamp-2 mt-0.5">{n.message}</p>}
                          <p className="text-[10px] text-slate-500 mt-1">{timeAgo(n.created_at)}</p>
                        </div>
                      </button>
                    ))
                  )}
                </div>
              </div>
            )}
          </div>

          {/* Signed-in user */}
          <div className="flex items-center gap-1.5 sm:gap-2 px-2 sm:px-3 py-1.5 rounded-xl border border-white/15 bg-white/10">
            {user ? <Avatar name={user.name} src={user.avatar_url} size={32} /> : <div className="w-7 h-7 rounded-lg bg-[#d9a85a]" />}
            <div className="text-left hidden sm:block">
              <div className="text-xs font-bold text-white leading-tight">{user?.name || 'Administrator'}</div>
              <div className="text-[10px] text-[#e6c28f] font-bold uppercase tracking-wider">{user?.role || 'ADMIN'}</div>
            </div>
          </div>

          {/* Logout Button */}
          <button
            onClick={logout}
            className="p-2 rounded-xl border border-white/15 bg-white/10 hover:bg-rose-500 hover:border-rose-400 text-white transition"
            title="Sign Out"
          >
            <LogOut className="w-4 h-4" />
          </button>
        </div>
      </div>
    </header>
  );
};
