import React, { useEffect, useMemo, useRef, useState } from 'react';
import { CalendarDays, ChevronLeft, ChevronRight } from 'lucide-react';

const MAROON = '#a3161b';
const WEEK = ['Su', 'Mo', 'Tu', 'We', 'Th', 'Fr', 'Sa'];
const startOfDay = (d: Date) => new Date(d.getFullYear(), d.getMonth(), d.getDate());
const sameDay = (a: Date, b: Date) =>
  a.getFullYear() === b.getFullYear() && a.getMonth() === b.getMonth() && a.getDate() === b.getDate();
const label = (d: Date) => d.toLocaleDateString('en-GB', { day: 'numeric', month: 'short', year: 'numeric' });

// Rounded date button that opens a calendar. Sundays and future dates can't be picked.
export const DatePill: React.FC<{ value: Date; onChange: (d: Date) => void }> = ({ value, onChange }) => {
  const [open, setOpen] = useState(false);
  const [view, setView] = useState(() => new Date(value.getFullYear(), value.getMonth(), 1));
  const ref = useRef<HTMLDivElement>(null);
  const today = startOfDay(new Date());

  // Jump the calendar to the selected month whenever the date changes.
  useEffect(() => {
    setView(new Date(value.getFullYear(), value.getMonth(), 1));
  }, [value]);

  // Close on outside click or Escape.
  useEffect(() => {
    if (!open) return;
    const onDown = (e: MouseEvent) => {
      if (ref.current && !ref.current.contains(e.target as Node)) setOpen(false);
    };
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape') setOpen(false);
    };
    document.addEventListener('mousedown', onDown);
    document.addEventListener('keydown', onKey);
    return () => {
      document.removeEventListener('mousedown', onDown);
      document.removeEventListener('keydown', onKey);
    };
  }, [open]);

  // Six weeks of cells so the grid never changes height.
  const days = useMemo(() => {
    const first = new Date(view.getFullYear(), view.getMonth(), 1);
    const start = new Date(first);
    start.setDate(1 - first.getDay());
    return Array.from({ length: 42 }, (_, i) => {
      const d = new Date(start);
      d.setDate(start.getDate() + i);
      return d;
    });
  }, [view]);

  const disabled = (d: Date) => d.getDay() === 0 || d > today;
  const pick = (d: Date) => {
    if (disabled(d)) return;
    onChange(startOfDay(d));
    setOpen(false);
  };
  const canGoNext = new Date(view.getFullYear(), view.getMonth() + 1, 1) <= today;

  return (
    <div ref={ref} className="relative">
      <button
        type="button"
        onClick={() => setOpen((o) => !o)}
        aria-haspopup="dialog"
        aria-expanded={open}
        className="flex items-center gap-2 rounded-full border border-[#ded9cf] bg-white px-4 py-2 text-xs font-semibold text-slate-800 shadow-sm transition hover:border-[#a3161b]/40 hover:bg-[#fff6f4] hover:shadow"
      >
        <CalendarDays className="h-4 w-4" style={{ color: MAROON }} />
        {label(value)}
      </button>

      {open && (
        <div role="dialog" className="absolute right-0 z-50 mt-2 w-72 rounded-2xl border border-slate-200 bg-white p-4 shadow-xl">
          <div className="mb-3 flex items-center justify-between">
            <button
              type="button"
              onClick={() => setView(new Date(view.getFullYear(), view.getMonth() - 1, 1))}
              className="rounded-full p-1.5 transition hover:bg-slate-100"
              aria-label="Previous month"
            >
              <ChevronLeft className="h-4 w-4" />
            </button>
            <span className="text-sm font-bold text-slate-900">
              {view.toLocaleDateString('en-GB', { month: 'long', year: 'numeric' })}
            </span>
            <button
              type="button"
              disabled={!canGoNext}
              onClick={() => setView(new Date(view.getFullYear(), view.getMonth() + 1, 1))}
              className="rounded-full p-1.5 transition hover:bg-slate-100 disabled:opacity-30"
              aria-label="Next month"
            >
              <ChevronRight className="h-4 w-4" />
            </button>
          </div>

          <div className="grid grid-cols-7 gap-1 text-center text-[11px] font-semibold text-slate-500">
            {WEEK.map((w) => (
              <div key={w} className="py-1">{w}</div>
            ))}
          </div>

          <div className="mt-1 grid grid-cols-7 gap-1">
            {days.map((d) => {
              const inMonth = d.getMonth() === view.getMonth();
              const selected = sameDay(d, value);
              const isToday = sameDay(d, today);
              const off = disabled(d);
              return (
                <button
                  key={d.toISOString()}
                  type="button"
                  disabled={off}
                  onClick={() => pick(d)}
                  className={[
                    'h-9 rounded-xl text-xs font-semibold transition',
                    inMonth ? '' : 'text-slate-300',
                    off ? 'cursor-not-allowed text-slate-300 line-through' : 'hover:bg-[#fff6f4] hover:scale-105',
                    selected ? 'bg-[#a3161b] text-white shadow hover:bg-[#8c1118]' : '',
                    isToday && !selected ? 'ring-1 ring-[#a3161b]' : '',
                  ].join(' ')}
                >
                  {d.getDate()}
                </button>
              );
            })}
          </div>

          <div className="mt-3 flex items-center justify-between text-xs font-semibold">
            {today.getDay() !== 0 ? (
              <button
                type="button"
                onClick={() => pick(today)}
                className="rounded-full px-3 py-1 text-[#a3161b] transition hover:bg-[#fff6f4]"
              >
                Today
              </button>
            ) : <span />}
            <button
              type="button"
              onClick={() => setOpen(false)}
              className="rounded-full px-3 py-1 text-slate-500 transition hover:bg-slate-100"
            >
              Close
            </button>
          </div>
        </div>
      )}
    </div>
  );
};
