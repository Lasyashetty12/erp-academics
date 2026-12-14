export interface Building { id: string; name: string; use: string; floors: number; landmark: string; incharge: string; phone: string }
export interface Site { id: string; campus: string; name: string; buildings: Building[] }
export const CAMPUSES = [{ id: 'dvg', name: 'Campus A', code: 'A' }, { id: 'smg', name: 'Campus B', code: 'B' }];
export const BUILDING_USES = ['Classrooms', 'Boys hostel', 'Girls hostel', 'Administration', 'Library', 'Laboratory', 'Canteen', 'Auditorium', 'Other'];

const KEY = 'mt-sites';
const ACTIVE = 'mt-active-site';
// Buildings are entered by the college; there are none to start with.
const bld = (id: string, name: string, use: string, floors: number, landmark: string, incharge: string, phone: string): Building => ({ id, name, use, floors, landmark, incharge, phone });
const DUMMY: Record<string, Building[]> = {};
const defaults = (): Site[] => CAMPUSES.flatMap((c) => [
  { id: `${c.id}-1`, campus: c.id, name: 'Old campus', buildings: DUMMY[`${c.id}-1`] || [] },
  { id: `${c.id}-2`, campus: c.id, name: 'New campus', buildings: DUMMY[`${c.id}-2`] || [] }
]);
const SEEDED = 'mt-sites-seeded';

export const loadSites = (): Site[] => {
  try {
    const v = localStorage.getItem(KEY);
    if (v) {
      const list = JSON.parse(v) as Site[];
      // Sites saved before the sample buildings existed: fill the empty ones once.
      if (!localStorage.getItem(SEEDED)) {
        localStorage.setItem(SEEDED, '1');
        if (list.every((x) => x.buildings.length === 0)) {
          const seeded = list.map((x) => ({ ...x, buildings: DUMMY[x.id] || [] }));
          localStorage.setItem(KEY, JSON.stringify(seeded));
          return seeded;
        }
      }
      return list;
    }
    localStorage.setItem(SEEDED, '1');
  } catch { /* storage blocked */ }
  return defaults();
};
export const saveSites = (list: Site[]) => { try { localStorage.setItem(KEY, JSON.stringify(list)); } catch { /* storage blocked */ } };

export const activeSiteId = (): string => {
  try { return localStorage.getItem(ACTIVE) || 'dvg-1'; } catch { return 'dvg-1'; }
};
export const setActiveSiteId = (id: string) => { try { localStorage.setItem(ACTIVE, id); } catch { /* storage blocked */ } };

// The first site keeps the original storage key so classrooms saved before branches existed still load.
export const siteStorageKey = (base: string, siteId = activeSiteId()) => (siteId === 'dvg-1' ? base : `${base}:${siteId}`);

export const siteLabel = (id: string): string => {
  const x = loadSites().find((s) => s.id === id);
  return x ? `${CAMPUSES.find((c) => c.id === x.campus)?.name ?? ''} · ${x.name}`.replace(/^ · /, '') : id;
};
