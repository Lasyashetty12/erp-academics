import { getCampuses } from './campuses';

// The college campuses entered in Blueprint, as the exam screens list them.
export interface Site { id: string; name: string }
export const loadSites = (): Site[] => getCampuses('COLLEGE').map(({ id, name }) => ({ id, name }));
export const activeSiteId = (): string => loadSites()[0]?.id ?? '';
export const siteLabel = (id: string): string => loadSites().find((s) => s.id === id)?.name ?? '';
