import { Construction } from 'lucide-react';

/** Shown for a screen whose API is not connected yet. Same frame and palette as the rest of the app. */
export function ComingSoon({ tab }: { tab: string }) {
  const label = tab.replace(/[-_]/g, ' ').replace(/\b\w/g, (c) => c.toUpperCase());
  return (
    <div className="mx-auto mt-16 max-w-md rounded-2xl border border-slate-200 bg-white p-8 text-center shadow-sm">
      <Construction className="mx-auto mb-3 h-10 w-10 text-[#a3161b]" />
      <h2 className="text-lg font-semibold text-slate-800">{label}</h2>
      <p className="mt-2 text-sm text-slate-500">This screen is being connected to the campus database and will be available soon.</p>
    </div>
  );
}
