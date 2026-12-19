import { apiFetch } from '../services/api';
// Photos and edits are saved on the server only. Copies an earlier version left in this browser are ignored, so
// they can never cover what the database holds.
export const getPhoto = (_id?: string): string | undefined => undefined;
export const savePhoto = (_id: string, _dataUrl: string) => false;
export const getEdits = (_id: string): Record<string, string> => ({});
export const saveEdits = (_id: string, _edits: Record<string, string>) => false;

// shrink a picked image to a small JPEG so it is cheap to store with the record
export const compressImage = (file: File, max = 360): Promise<string> =>
  new Promise((resolve, reject) => {
    const img = new Image(); const url = URL.createObjectURL(file);
    img.onload = () => {
      const k = Math.min(1, max / Math.max(img.width, img.height));
      const c = document.createElement('canvas'); c.width = Math.round(img.width * k); c.height = Math.round(img.height * k);
      c.getContext('2d')!.drawImage(img, 0, 0, c.width, c.height);
      URL.revokeObjectURL(url); resolve(c.toDataURL('image/jpeg', 0.82));
    };
    img.onerror = () => { URL.revokeObjectURL(url); reject(new Error('bad image')); };
    img.src = url;
  });

/** Shrink a picked photo and save it on the server; resolves to the saved photo address. */
export const uploadPhoto = async (path: string, file: File): Promise<string> => {
  const small = await (await fetch(await compressImage(file, 480))).blob();
  const body = new FormData();
  body.append('photo', small, 'photo.jpg');
  return (await apiFetch<{ photoUrl: string }>(path, { method: 'POST', body })).photoUrl;
};
