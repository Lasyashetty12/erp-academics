import React, { useEffect, useMemo, useRef, useState } from 'react';
import { CalendarDays, ChevronLeft, ChevronRight } from 'lucide-react';

const MAROON = '#a3161b';
const WEEK = ['Su', 'Mo', 'Tu', 'We', 'Th', 'Fr', 'Sa'];
const CLOSE_MS = 140;

const startOfDay = (d: Date) => new Date(d.getFullYear(), d.getMonth(), d.getDate());
const sameDay = (a: Date, b: Date) =>
  a.getFullYear() === b.getFullYear() && a.getMonth() === b.getMonth() && a.getDate() === b.getDate();
const iso = (d: Date) => `${d.getFullYear()}-${d.getMonth()}-${d.getDate()}`;
const label = (d: Date) => d.toLocaleDateString('en-GB', { day: 'numeric', month: 'short', year: 'numeric' });

// Animations. Reduced-motion users get none of them.
const STYLE = `
.dp-box-in { animation: dp-in 220ms cubic-bezier(.2,.8,.2,1) both; }
.dp-box-out { animation: dp-out ${CLOSE_MS}ms ease-in both; }
@keyframes dp-in { from { opacity: 0; transform: translateY(-8px) scale(.96); } to { opacity: 1; transform: none; } }
@keyframes dp-out { to { opacity: 0; transform: translateY(-6px) scale(.97); } }
.dp-slide-next { animation: dp-next 260ms cubic-bezier(.2,.8,.2,1) both; }
.dp-slide-prev { animation: dp-prev 260ms cubic-bezier(.2,.8,.2,1) both; }
@keyframes dp-next { from { opacity: 0; transform: translateX(16px); } to { opacity: 1; transform: none; } }
@keyframes dp-prev { from { opacity: 0; transform: translateX(-16px); } to { opacity: 1; transform: none; } }
.dp-pop-in { animation: dp-pop 260ms cubic-bezier(.34,1.56,.64,1) both; }
@keyframes dp-pop { from { transform: scale(.6); } to { transform: none; } }
.dp-shake { animation: dp-shake 320ms ease-in-out; }
@keyframes dp-shake { 0%, 100% { transform: translateX(0); } 25% { transform: translateX(-4px); } 75% { transform: translateX(4px); } }
@media (prefers-reduced-motion: reduce) {
  .dp-box-in, .dp-box-out, .dp-slide-next, .dp-slide-prev, .dp-pop-in, .dp-shake { animation: none !important; }
}
`;

// Rounded date button that opens a calendar. Sundays and future dates can't be picked.
// Keys: arrows move, PageUp/PageDown change month, Enter selects, Escape closes.
export interface DatePillProps {
  value: Date;
  onChange: (d: Date) => void;
  /** Let dates after today be picked (exam and test scheduling). */
  allowFuture?: boolean;
  /** Let Sundays be picked. */
  allowSunday?: boolean;
  min?: Date;
  max?: Date;
  /** 'field' looks like a form input and opens to the left edge. */
  look?: 'pill' | 'field';
  className?: string;
  placeholder?: string;
  /** With no value, the trigger shows the placeholder. */
  empty?: boolean;
  disabled?: boolean;
}

export const DatePill: React.FC<DatePillProps> = ({ value, onChange, allowFuture, allowSunday, min, max, look = 'pill', className, placeholder, empty, disabled }) => {
  const [open, setOpen] = useState(false);
  const [closing, setClosing] = useState(false);
  const [view, setView] = useState(() => new Date(value.getFullYear(), value.getMonth(), 1));
  const [focus, setFocus] = useState<Date>(() => startOfDay(value));
  const [dir, setDir] = useState<'next' | 'prev'>('next');
  const [shakeIso, setShakeIso] = useState<string | null>(null);

  const ref = useRef<HTMLDivElement>(null);
  const gridRef = useRef<HTMLDivElement>(null);
  const timer = useRef<number | undefined>(undefined);
  const kbd = useRef(false); // true when the user navigates with the keyboard, so focus follows
  const today = startOfDay(new Date());

  // Keep the calendar in step when the chosen date changes from outside.
  useEffect(() => {
    setView(new Date(value.getFullYear(), value.getMonth(), 1));
    setFocus(startOfDay(value));
  }, [value]);

  useEffect(() => () => window.clearTimeout(timer.current), []);

  // Close on outside click.
  useEffect(() => {
    if (!open) return;
    const onDown = (e: MouseEvent) => {
      if (ref.current && !ref.current.contains(e.target as Node)) close();
    };
    document.addEventListener('mousedown', onDown);
    return () => document.removeEventListener('mousedown', onDown);
  }, [open]);

  // Move real focus to the highlighted day when the keyboard is in use.
  useEffect(() => {
    if (!open || closing || !kbd.current) return;
    kbd.current = false;
    gridRef.current?.querySelector<HTMLButtonElement>(`[data-iso="${iso(focus)}"]`)?.focus();
  }, [focus, view, open, closing]);

  const close = () => {
    window.clearTimeout(timer.current);
    setClosing(true);
    timer.current = window.setTimeout(() => {
      setOpen(false);
      setClosing(false);
    }, CLOSE_MS);
  };

  const toggle = () => {
    if (open && !closing) {
      close();
      return;
    }
    window.clearTimeout(timer.current);
    setClosing(false);
    setOpen(true);
    setView(new Date(value.getFullYear(), value.getMonth(), 1));
    setFocus(startOfDay(value));
  };

  // Six weeks of cells, so the grid keeps the same height every month.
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

  const isOff = (d: Date) =>
    (!allowSunday && d.getDay() === 0) || (!allowFuture && d > today) || (min != null && d < startOfDay(min)) || (max != null && d > startOfDay(max));
  const lastMonthStart = (): Date | null => {
    const cap = max ? startOfDay(max) : allowFuture ? null : today;
    return cap ? new Date(cap.getFullYear(), cap.getMonth(), 1) : null;
  };

  const isFarOff = (d: Date) => (!allowFuture && d > today) || (max != null && d > startOfDay(max));

  const pick = (d: Date) => {
    if (isOff(d)) {
      // Tapping a day that can't be picked shakes it.
      setShakeIso(iso(d));
      window.setTimeout(() => setShakeIso(null), 340);
      return;
    }
    onChange(startOfDay(d));
    close();
  };

  const shiftMonth = (n: number) => {
    const next = new Date(view.getFullYear(), view.getMonth() + n, 1);
    const cap = lastMonthStart();
    if (cap && next > cap) return;
    setDir(n > 0 ? 'next' : 'prev');
    setView(next);
  };

  const move = (delta: number) => {
    const next = new Date(focus);
    next.setDate(focus.getDate() + delta);
    if (isFarOff(next)) return;
    kbd.current = true;
    if (next.getMonth() !== view.getMonth() || next.getFullYear() !== view.getFullYear()) {
      setDir(next > view ? 'next' : 'prev');
      setView(new Date(next.getFullYear(), next.getMonth(), 1));
    }
    setFocus(startOfDay(next));
  };

  const jump = (n: number) => {
    const base = new Date(focus.getFullYear(), focus.getMonth() + n, 1);
    const last = new Date(base.getFullYear(), base.getMonth() + 1, 0).getDate();
    const target = new Date(base.getFullYear(), base.getMonth(), Math.min(focus.getDate(), last));
    if (isFarOff(target)) return;
    kbd.current = true;
    setDir(n > 0 ? 'next' : 'prev');
    setView(base);
    setFocus(startOfDay(target));
  };

  const onBoxKey = (e: React.KeyboardEvent) => {
    const keys: Record<string, () => void> = {
      ArrowLeft: () => move(-1),
      ArrowRight: () => move(1),
      ArrowUp: () => move(-7),
      ArrowDown: () => move(7),
      PageUp: () => jump(-1),
      PageDown: () => jump(1),
      Escape: () => close(),
    };
    const fn = keys[e.key];
    if (fn) {
      e.preventDefault();
      fn();
    }
  };

  const cap = lastMonthStart();
  const nextDisabled = cap != null && new Date(view.getFullYear(), view.getMonth() + 1, 1) > cap;

  return (
    <div ref={ref} className={`relative ${look === 'field' ? 'w-full' : ''}`}>
      <style>{STYLE}</style>
      <button
        type="button"
        onClick={toggle}
        onKeyDown={(e) => {
          if (e.key === 'ArrowDown' && !open) {
            e.preventDefault();
            kbd.current = true;
            toggle();
          }
        }}
        aria-haspopup="dialog"
        aria-expanded={open}
        disabled={disabled}
        className={
          look === 'field'
            ? `group flex w-full items-center gap-2 text-left disabled:opacity-60 ${className ?? 'rounded-xl border border-slate-200 bg-white px-3 py-2 text-sm'}`
            : 'group flex items-center gap-2 rounded-full border border-[#ded9cf] bg-white px-4 py-2 text-xs font-semibold text-slate-800 shadow-sm transition-all duration-200 hover:-translate-y-0.5 hover:border-[#a3161b]/40 hover:bg-[#fff6f4] hover:shadow-md active:scale-95'
        }
      >
        <CalendarDays
          className="h-4 w-4 shrink-0 transition-transform duration-300 group-hover:-rotate-12"
          style={{ color: MAROON }}
        />
        {empty ? <span className="text-slate-400">{placeholder ?? 'Select date'}</span> : label(value)}
      </button>

      {open && (
        <div
          role="dialog"
          aria-label="Choose date"
          onKeyDown={onBoxKey}
          className={`absolute ${look === 'field' ? 'left-0' : 'right-0'} z-[70] mt-2 w-72 origin-top-right rounded-2xl border border-slate-200 bg-white p-4 shadow-xl ${
            closing ? 'dp-box-out' : 'dp-box-in'
          }`}
        >
          <div className="mb-3 flex items-center justify-between">
            <button
              type="button"
              onClick={() => shiftMonth(-1)}
              className="rounded-full p-1.5 transition-all duration-150 hover:scale-110 hover:bg-slate-100 active:scale-90"
              aria-label="Previous month"
            >
              <ChevronLeft className="h-4 w-4" />
            </button>
            <span key={`${view.getFullYear()}-${view.getMonth()}-t`} className={`text-sm font-bold text-slate-900 ${dir === 'next' ? 'dp-slide-next' : 'dp-slide-prev'}`}>
              {view.toLocaleDateString('en-GB', { month: 'long', year: 'numeric' })}
            </span>
            <button
              type="button"
              aria-disabled={nextDisabled || undefined}
              onClick={() => shiftMonth(1)}
              className={`rounded-full p-1.5 transition-all duration-150 active:scale-90 ${
                nextDisabled ? 'cursor-not-allowed opacity-30' : 'hover:scale-110 hover:bg-slate-100'
              }`}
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

          <div
            key={`${view.getFullYear()}-${view.getMonth()}`}
            ref={gridRef}
            className={`mt-1 grid grid-cols-7 gap-1 ${dir === 'next' ? 'dp-slide-next' : 'dp-slide-prev'}`}
          >
            {days.map((d) => {
              const inMonth = d.getMonth() === view.getMonth();
              const selected = sameDay(d, value);
              const isToday = sameDay(d, today);
              const off = isOff(d);
              const key = iso(d);
              return (
                <button
                  key={key}
                  type="button"
                  data-iso={key}
                  tabIndex={sameDay(d, focus) ? 0 : -1}
                  aria-disabled={off || undefined}
                  aria-selected={selected || undefined}
                  aria-label={d.toDateString()}
                  onClick={() => pick(d)}
                  className={[
                    'h-9 rounded-xl text-xs font-semibold transition-all duration-150 outline-none focus-visible:ring-2 focus-visible:ring-[#a3161b]/50',
                    inMonth ? '' : 'text-slate-300',
                    off
                      ? 'cursor-not-allowed text-slate-300 line-through'
                      : 'hover:-translate-y-0.5 hover:bg-[#fff6f4] hover:text-[#a3161b] hover:shadow-sm active:scale-90',
                    selected ? 'dp-pop-in bg-[#a3161b] text-white shadow-md hover:bg-[#8c1118] hover:text-white' : '',
                    isToday && !selected ? 'ring-1 ring-[#a3161b]' : '',
                    shakeIso === key ? 'dp-shake' : '',
                  ].join(' ')}
                >
                  {d.getDate()}
                </button>
              );
            })}
          </div>

          <div className="mt-3 flex items-center justify-between text-xs font-semibold">
            {!isOff(today) ? (
              <button
                type="button"
                onClick={() => pick(today)}
                className="rounded-full px-3 py-1 text-[#a3161b] transition-all duration-150 hover:scale-105 hover:bg-[#fff6f4] active:scale-95"
              >
                Today
              </button>
            ) : <span />}
            <button
              type="button"
              onClick={close}
              className="rounded-full px-3 py-1 text-slate-500 transition-all duration-150 hover:scale-105 hover:bg-slate-100 active:scale-95"
            >
              Close
            </button>
          </div>
        </div>
      )}
    </div>
  );
};
