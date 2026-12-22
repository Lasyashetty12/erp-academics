import { Campus, getCampuses, roomLabel } from './campuses';

// Classrooms entered in Blueprint: floors > rooms > benches.
export interface Classroom { id: string; floor: number; name: string; benches: number; columns: number; perBench: number; damaged: number[] }
export const floorName = (i: number) => (i === 0 ? 'Ground Floor' : `${i}${['th', 'st', 'nd', 'rd'][i % 10 > 3 || Math.floor(i / 10) === 1 ? 0 : i % 10]} Floor`);

export const classroomsOf = (c: Campus): Classroom[] => c.rooms.map((r) => ({ id: r.id!, floor: r.floor, name: roomLabel(r.name), benches: r.benches || 0, columns: r.columns || 3, perBench: r.per_bench || 0, damaged: r.damaged || [] }));
// Classrooms of one college campus, or of all of them.
export const loadClassroomsFor = (campusId: string): Classroom[] => getCampuses('COLLEGE').filter((c) => c.id === campusId).flatMap(classroomsOf).filter((r) => r.benches > 0); // rooms without benches set cannot be used for exams
export const loadClassrooms = (): Classroom[] => getCampuses('COLLEGE').flatMap(classroomsOf);
export const workingBenches = (r: Classroom) => r.benches - r.damaged.length;
export const roomCapacity = (r: Classroom) => workingBenches(r) * r.perBench;
export const totalCapacity = (list: Classroom[]) => list.reduce((a, r) => a + roomCapacity(r), 0);
