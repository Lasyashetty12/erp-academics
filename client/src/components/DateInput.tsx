import React from 'react';
import { DatePill } from './DatePill';

const parse = (v: string): Date | null => {
  const m = /^(\d{4})-(\d{2})-(\d{2})/.exec(v || '');
  return m ? new Date(+m[1], +m[2] - 1, +m[3]) : null;
};
const toIso = (d: Date) => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`;

interface Props {
  value?: string;
  onChange?: (e: { target: { value: string } }) => void;
  className?: string;
  required?: boolean;
  disabled?: boolean;
  min?: string;
  max?: string;
  placeholder?: string;
  [extra: string]: unknown;
}

/** Drop-in for <input type="date">: same value (YYYY-MM-DD) and onChange(e.target.value), but opens the app's popup calendar. */
export const DateInput: React.FC<Props> = ({ value, onChange, className, required, disabled, min, max, placeholder }) => {
  const d = parse(value ?? '');
  return (
    <div className="relative w-full">
      <DatePill
        look="field"
        value={d ?? new Date()}
        empty={!d}
        placeholder={placeholder}
        className={className}
        disabled={disabled}
        allowFuture
        allowSunday
        min={min ? parse(min) ?? undefined : undefined}
        max={max ? parse(max) ?? undefined : undefined}
        onChange={(x) => onChange?.({ target: { value: toIso(x) } })}
      />
      {required && <input tabIndex={-1} aria-hidden required value={value ?? ''} onChange={() => {}} className="pointer-events-none absolute bottom-0 left-1/2 h-0 w-0 opacity-0" />}
    </div>
  );
};
