import React, { createContext, useCallback, useContext, useEffect, useMemo, useState } from 'react';
import { apiFetch } from '../services/api';

export interface Brand { collegeName: string; tagline: string; campusName: string; logo: string }

export const DEFAULT_BRAND: Brand = {
  collegeName: 'Manchester PU College',
  tagline: 'Campus ERP',
  campusName: 'Manchester Campus',
  logo: '',
};

const KEY = 'mt-brand';
const read = (): Brand => {
  try { return { ...DEFAULT_BRAND, ...JSON.parse(localStorage.getItem(KEY) || '{}') }; } catch { return DEFAULT_BRAND; }
};
let current: Brand = read();

/** For non-React code (PDF headers etc.). */
export const brandName = () => current.collegeName;
export const brandCampus = () => current.campusName;

interface Ctx { brand: Brand; logo: string; logoSm: string; save: (patch: Partial<Brand>) => Promise<void>; reset: () => Promise<void> }
const BrandCtx = createContext<Ctx | null>(null);

export const BrandProvider: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const [brand, setBrand] = useState<Brand>(current);

  const apply = useCallback((b: Brand) => {
    current = b; setBrand(b);
    try { localStorage.setItem(KEY, JSON.stringify(b)); } catch { /* storage unavailable */ }
  }, []);

  useEffect(() => {
    apiFetch<{ branding: Partial<Brand> }>('/branding')
      .then((r) => apply({ ...DEFAULT_BRAND, ...r.branding }))
      .catch(() => { /* keep cached/default */ });
  }, [apply]);

  useEffect(() => {
    if (!brand.logo) return;
    let link = document.querySelector<HTMLLinkElement>('link[rel="icon"]');
    if (!link) { link = document.createElement('link'); link.rel = 'icon'; document.head.appendChild(link); }
    link.href = brand.logo;
  }, [brand.logo]);

  const save = useCallback(async (patch: Partial<Brand>) => {
    const r = await apiFetch<{ branding: Partial<Brand> }>('/branding', { method: 'PUT', body: JSON.stringify(patch) });
    apply({ ...DEFAULT_BRAND, ...r.branding });
  }, [apply]);

  const reset = useCallback(async () => {
    // empty strings clear the stored value; names fall back to defaults
    const r = await apiFetch<{ branding: Partial<Brand> }>('/branding', {
      method: 'PUT',
      body: JSON.stringify({ collegeName: DEFAULT_BRAND.collegeName, tagline: DEFAULT_BRAND.tagline, campusName: DEFAULT_BRAND.campusName, logo: '' }),
    });
    apply({ ...DEFAULT_BRAND, ...r.branding });
  }, [apply]);

  const value = useMemo<Ctx>(() => ({ brand, logo: brand.logo || '/logo.png', logoSm: brand.logo || '/logo-sm.png', save, reset }), [brand, save, reset]);
  return <BrandCtx.Provider value={value}>{children}</BrandCtx.Provider>;
};

export const useBrand = (): Ctx => {
  const c = useContext(BrandCtx);
  if (!c) throw new Error('useBrand must be used inside BrandProvider');
  return c;
};
