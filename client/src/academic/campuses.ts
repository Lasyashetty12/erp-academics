import { apiFetch } from '../services/api';
import { BlockDef, floorLabel, setBlocks } from './sampleData';

// Campuses entered in Blueprint, saved on the server. The last loaded list is kept here because the exam,
// timetable and hostel screens read it while drawing; CampusGate loads it before any of them opens.
export type CampusKind = 'COLLEGE' | 'HOSTEL';
export type HostelType = 'BOYS' | 'GIRLS';
export interface CampusRoom { id?: string; floor: number; name: string; benches?: number; columns?: number; per_bench?: number; damaged?: number[]; beds?: number; occupied?: number }
export interface CampusInput {
  kind: CampusKind; hostel_type: HostelType | null; name: string; landmark: string; in_charge: string; phone: string; floors: number; rooms: CampusRoom[];
}
export interface Campus extends CampusInput { id: string }

// Numbered rooms are saved as "101" (other screens write "Room" in front); named ones like "Physics Lab" as they are.
export const roomLabel = (name: string) => (/^\d/.test(name) ? `Room ${name}` : name);

let cached: Campus[] = [];
export const getCampuses = (kind?: CampusKind) => (kind ? cached.filter((c) => c.kind === kind) : cached);

const toBlock = (c: Campus): BlockDef => ({
  id: c.id, name: c.name, gender: c.hostel_type === 'GIRLS' ? 'Female' : 'Male', shape: 'bar', warden: { name: c.in_charge || '-', phone: c.phone },
  floors: Array.from({ length: c.floors }, (_, f) => ({ name: floorLabel(f), rooms: c.rooms.filter((r) => r.floor === f).map((r) => ({ label: roomLabel(r.name), share: r.beds || 0, id: r.id })) })),
});
let blocksKey = '[]';
export const setCampuses = (list: Campus[]) => {
  cached = list;
  const blocks = getCampuses('HOSTEL').map(toBlock);
  const key = JSON.stringify(blocks);
  if (key !== blocksKey) { blocksKey = key; setBlocks(blocks); } // only when changed: it also clears an applied room shuffle
};

export const fetchCampuses = async (branchId: string): Promise<Campus[]> =>
  (await apiFetch<{ campuses: Campus[] }>(`/blueprint/campuses?branch_id=${encodeURIComponent(branchId)}`)).campuses;

export const saveCampus = async (branchId: string, input: CampusInput, id?: string): Promise<Campus> =>
  (await apiFetch<{ campus: Campus }>(id ? `/blueprint/campuses/${id}` : '/blueprint/campuses', {
    method: id ? 'PUT' : 'POST', body: JSON.stringify({ ...input, branch_id: branchId }),
  })).campus;
/** Save one classroom's benches; gives back the whole campus. Benches are numbered from 1, row by row from the board. */
export const saveBenches = async (roomId: string, input: { rows: number; columns: number; per_bench: number; damaged: number[] }): Promise<Campus> =>
  (await apiFetch<{ campus: Campus }>(`/blueprint/rooms/${roomId}`, { method: 'PUT', body: JSON.stringify(input) })).campus;
export const deleteCampus = (id: string) => apiFetch(`/blueprint/campuses/${id}`, { method: 'DELETE' });

export const roomSize = (kind: CampusKind, r: CampusRoom) => (kind === 'HOSTEL' ? r.beds || 0 : ((r.benches || 0) - (r.damaged?.length || 0)) * (r.per_bench || 0));
export const campusSize = (c: CampusInput) => c.rooms.reduce((a, r) => a + roomSize(c.kind, r), 0);

// Which campuses a role may change. The server checks the same rule.
export const editableKinds = (role = ''): CampusKind[] =>
  ['ADMIN', 'PRINCIPAL'].includes(role) ? ['COLLEGE', 'HOSTEL'] : ['WARDEN', 'HEAD_WARDEN'].includes(role) ? ['HOSTEL'] : [];
