import { accountStaff } from '../academic/sampleData';
import React, { createContext, useContext, useState, useEffect } from 'react';
import { apiFetch, setCsrfToken } from '../services/api';

export type UserRole =
  | 'ADMIN'
  | 'PRINCIPAL'
  | 'HOD'
  | 'TEACHER'
  | 'FLOOR_ATTENDER'
  | 'NON_TEACHING_STAFF'
  | 'GATE_STAFF'
  | 'WARDEN'
  | 'HEAD_WARDEN'
  | 'STUDENT'
  | 'PARENT'
  | 'EXAM_DEPARTMENT';

export interface User {
  id: string;
  username: string;
  role: UserRole;
  name: string;
  email?: string;
  phone?: string;
  branch_id: string;
  branch_name?: string;
  branch_code?: string;
  branch_city?: string;
  avatar_url?: string;
  staff_category?: string;
  teacher_id?: string;
  student_id?: string;
  actualRole?: UserRole;   // the login's real role (the screens use ADMIN for every staff account)
  staffId?: string;        // the person in the staff list this login belongs to
}

export interface Branch {
  id: string;
  name: string;
  code: string;
  city: string;
  address: string;
  phone: string;
  email: string;
  principal_name: string;
}

// Placeholder shown only until the real branch list loads (or while no branch has been added yet).
const DEFAULT_BRANCHES: Branch[] = [
  {
    id: 'branch-default',
    name: 'Your College',
    code: 'COLLEGE',
    city: '',
    address: '',
    phone: '',
    email: '',
    principal_name: ''
  }
];

interface AuthContextType {
  user: User | null;
  branches: Branch[];
  currentBranch: Branch | null;
  isLoading: boolean;
  login: (identifier: string, password?: string) => Promise<void>;
  logout: () => void;
  switchBranch: (branchId: string) => void;
  setMyPhoto: (url: string) => void;
}

// The server may spell a role in another case or style ("admin", "Super Admin"); the screens compare against the codes above.
const normUser = (u: User | null | undefined): User | null => {
  if (!u) return null;
  const r = String(u.role || '').trim().toUpperCase().replace(/[\s-]+/g, '_');
  const role = (r === 'SUPERUSER' || r === 'SUPER_ADMIN' || r === 'ADMINISTRATOR' ? 'ADMIN' : r) as UserRole;
  // Django sends full_name; the screens read name and branch_id.
  const name = u.name || (u as { full_name?: string }).full_name || u.username || '';
  return { ...u, name, branch_id: u.branch_id || 'branch-default', role };
};

const AuthContext = createContext<AuthContextType | undefined>(undefined);

export const AuthProvider: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  // a user remembered from the last visit shows the workspace straight away; the server check runs in the background
  const cached = (() => { try { return JSON.parse(localStorage.getItem('mt-last-user') || 'null') as User | null; } catch { return null; } })();
  const [user, setUser] = useState<User | null>(normUser(cached));
  const [branches, setBranches] = useState<Branch[]>(DEFAULT_BRANCHES);
  const [currentBranch, setCurrentBranch] = useState<Branch | null>(DEFAULT_BRANCHES[0]);
  const [isLoading, setIsLoading] = useState<boolean>(!cached);

  // Load branches
  useEffect(() => {
    async function loadBranches() {
      try {
        const res = await apiFetch<{ branches: Branch[] }>('/branches');
        if (res?.branches && res.branches.length > 0) {
          // Keep the FULL branch list: the effect below needs it to find the logged-in user's own branch_id.
          setBranches(res.branches);
          setCurrentBranch(res.branches[0]);
        }
      } catch {
        setBranches(DEFAULT_BRANCHES);
        setCurrentBranch(DEFAULT_BRANCHES[0]);
      }
    }
    loadBranches();
  }, []);

  // Ask the server who is signed in (the session lives in an httpOnly cookie)
  useEffect(() => {
    async function checkAuth() {
      try {
        // Django returns the user object itself, without a wrapper.
        const res = await apiFetch<User>('/auth/me');
        setUser(normUser(res));
      } catch {
        setUser(null);
      } finally {
        setIsLoading(false);
      }
    }

    checkAuth();
  }, []);

  useEffect(() => { try { if (user) localStorage.setItem('mt-last-user', JSON.stringify(user)); else if (!isLoading) localStorage.removeItem('mt-last-user'); } catch { /* ignore */ } }, [user, isLoading]);

  // Update current branch based on user
  useEffect(() => {
    if (user && branches.length > 0) {
      const found = branches.find((b) => b.id === user.branch_id) || branches[0];
      setCurrentBranch(found);
    }
  }, [user, branches]);

  const login = async (identifier: string, password: string = '', silent = false) => {
    if (!silent) setIsLoading(true);
    try {
      // Django authenticates by username, and returns the signed-in user.
      const res = await apiFetch<User>('/auth/login', {
        method: 'POST',
        body: JSON.stringify({ username: identifier, password })
      });
      setUser(normUser(res));
    } catch (err) {
      console.error('Login error', err);
      throw err;
    } finally {
      if (!silent) setIsLoading(false);
    }
  };

  const logout = () => {
    apiFetch('/auth/logout', { method: 'POST' }).catch(() => undefined);
    try { localStorage.removeItem('mt-last-user'); } catch { /* ignore */ }
    setUser(null);
  };

  const setMyPhoto = (url: string) => setUser((u) => (u ? { ...u, avatar_url: url } : u));

  const switchBranch = (branchId: string) => {
    const b = branches.find((item) => item.id === branchId) || branches[0] || DEFAULT_BRANCHES[0];
    if (b && user) {
      setCurrentBranch(b);
      setUser({ ...user, branch_id: b.id, branch_name: b.name, branch_code: b.code, branch_city: b.city });
    }
  };

  return (
    <AuthContext.Provider
      value={{
        user: user && user.role !== 'STUDENT' && user.role !== 'PARENT' ? (() => { const st = accountStaff(user.email, user.role); return { ...user, name: st?.name || user.name, staffId: (user as { staff_id?: string }).staff_id ?? st?.id }; })() : user,
        branches,
        currentBranch,
        isLoading,
        login,
        logout,
        setMyPhoto, switchBranch
      }}
    >
      {children}
    </AuthContext.Provider>
  );
};

export function useAuth() {
  const context = useContext(AuthContext);
  if (!context) {
    throw new Error('useAuth must be used within an AuthProvider');
  }
  return context;
}
